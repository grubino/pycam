"""End-to-end API workflow tests: assets -> project -> toolpath generation -> export."""

import json
import time
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from cam.api.app import create_app

FIXTURES = Path(__file__).resolve().parent / "fixtures"
REFERENCE_GCODE = (FIXTURES / "legacy_slice_reference.ngc").read_text()
REFERENCE_JSON = json.loads((FIXTURES / "legacy_slice_reference.json").read_text())["tp1"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def _upload_box(client):
    content = (FIXTURES / "Box0.stl").read_bytes()
    response = client.post("/api/assets", files={"file": ("Box0.stl", content, "model/stl")})
    assert response.status_code == 201, response.text
    return response.json()


def _flow_doc(asset_id):
    return {
        "models": {"model1": {"source": {"type": "asset", "asset_id": asset_id}}},
        "tools": {"tool1": {"shape": "flat_bottom", "tool_id": 1, "diameter": 6, "feed": 300,
                            "spindle": {"speed": 1200, "spin_up_enabled": False}}},
        "processes": {"proc1": {"strategy": "slice", "path_pattern": "grid", "overlap": 0.1,
                                "step_down": 1.0, "grid_direction": "x",
                                "milling_style": "ignore"}},
        "bounds": {"bounds1": {"specification": "margins", "reference_models": ["model1"],
                               "lower": {"x": "5%", "y": "5%", "z": 0},
                               "upper": {"x": "5%", "y": "5%", "z": 2}}},
        "tasks": {"task1": {"type": "milling", "tool": "tool1", "process": "proc1",
                            "bounds": "bounds1", "collision_models": ["model1"]}},
        "toolpaths": {"tp1": {"source": {"type": "task", "item": "task1"}}},
        "export_settings": {"es1": {"gcode": {"safety_height": 20}}},
        "exports": {"export1": {"source": {"type": "toolpath", "items": ["tp1"]},
                                "format": {"type": "gcode", "dialect": "linuxcnc",
                                           "export_settings": "es1"}}},
    }


def test_asset_upload_metadata_and_geometry(client):
    asset = _upload_box(client)
    assert asset["kind"] == "stl"
    assert asset["meta"]["kind"] == "trimesh"
    assert asset["meta"]["triangle_count"] == 12
    geometry = client.get("/api/assets/{}/geometry".format(asset["id"])).json()
    assert geometry["kind"] == "trimesh"
    assert len(geometry["triangles"]) == 12
    assert len(client.get("/api/assets").json()) == 1
    assert client.get("/api/assets/{}".format(asset["id"])).status_code == 200
    assert client.delete("/api/assets/{}".format(asset["id"])).status_code == 204
    assert client.get("/api/assets/{}".format(asset["id"])).status_code == 404


def test_asset_upload_rejects_unknown_type(client):
    response = client.post("/api/assets", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert response.status_code == 400
    assert client.get("/api/assets").json() == []


def test_full_workflow_generate_export_download(client):
    asset = _upload_box(client)
    create = client.post("/api/projects", json={"name": "box", "doc": _flow_doc(asset["id"])})
    assert create.status_code == 201
    project = create.json()
    project_id = project["id"]
    assert project["revision"] == 1
    assert "model1" in project["doc"]["models"]

    # generate toolpath (sync mode -> completed immediately)
    response = client.post("/api/projects/{}/toolpaths/tp1/generate".format(project_id))
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "completed"
    assert job["result"]["toolpath"] == "tp1"
    assert job["result"]["stats"]["move_count"] == len(REFERENCE_JSON["moves"])
    assert job["result"]["stats"]["step_count"] > job["result"]["stats"]["move_count"]

    # stored toolpath result matches legacy reference
    stored = client.get("/api/projects/{}/toolpaths/tp1/result".format(project_id)).json()
    moves = [[m["action"], m["position"]] for m in stored["moves"] if m["action"] in (0, 1, 2)]
    assert len(moves) == len(REFERENCE_JSON["moves"])
    for legacy_move, new_move in zip(REFERENCE_JSON["moves"], moves):
        assert legacy_move[0] == new_move[0]
        for legacy_value, new_value in zip(legacy_move[1], new_move[1]):
            assert abs(legacy_value - new_value) < 1e-6
    listing = client.get("/api/projects/{}/toolpaths".format(project_id)).json()
    assert listing[0]["name"] == "tp1"

    # run export and download identical GCode
    response = client.post("/api/projects/{}/exports/export1/run".format(project_id))
    assert response.status_code == 200
    export_job = response.json()
    assert export_job["status"] == "completed"
    assert export_job["result"]["filename"] == "export1.ngc"
    download = client.get("/api/projects/{}/exports/export1/download".format(project_id))
    assert download.status_code == 200
    assert download.text == REFERENCE_GCODE

    # job lookup + websocket terminal event
    assert client.get("/api/jobs/{}".format(export_job["id"])).status_code == 200
    with client.websocket_connect("/api/jobs/{}/events".format(export_job["id"])) as websocket:
        event = websocket.receive_json()
        assert event["status"] == "completed"


def test_task_generate_and_delete_result(client):
    asset = _upload_box(client)
    project_id = client.post(
        "/api/projects", json={"name": "box", "doc": _flow_doc(asset["id"])}).json()["id"]
    response = client.post(
        "/api/projects/{}/tasks/task1/generate?result_name=custom".format(project_id))
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "completed"
    assert job["result"]["toolpath"] == "custom"
    assert client.get(
        "/api/projects/{}/toolpaths/custom/result".format(project_id)).status_code == 200
    assert client.delete(
        "/api/projects/{}/toolpaths/custom/result".format(project_id)).status_code == 204
    assert client.get(
        "/api/projects/{}/toolpaths/custom/result".format(project_id)).status_code == 404


def test_missing_definitions_return_404(client):
    asset = _upload_box(client)
    project_id = client.post(
        "/api/projects", json={"name": "box", "doc": _flow_doc(asset["id"])}).json()["id"]
    assert client.post(
        "/api/projects/{}/toolpaths/nope/generate".format(project_id)).status_code == 404
    assert client.post(
        "/api/projects/{}/tasks/nope/generate".format(project_id)).status_code == 404
    assert client.get(
        "/api/projects/{}/toolpaths/nope/result".format(project_id)).status_code == 404
    assert client.post(
        "/api/projects/{}/exports/nope/run".format(project_id)).status_code == 404
    assert client.get(
        "/api/projects/{}/exports/nope/download".format(project_id)).status_code == 404


def test_failed_job_records_error(client):
    asset = _upload_box(client)
    doc = _flow_doc(asset["id"])
    doc["toolpaths"]["broken"] = {"source": {"type": "copy", "original": "missing_toolpath"}}
    project_id = client.post(
        "/api/projects", json={"name": "box", "doc": doc}).json()["id"]
    response = client.post("/api/projects/{}/toolpaths/broken/generate".format(project_id))
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "failed"
    assert "missing_toolpath" in job["error"]


def test_yaml_flow_import_generate_and_export(client):
    yaml_data = {
        "models": {"model1": {"source": {"type": "file",
                                         "location": str(FIXTURES / "Box0.stl")}}},
        "tools": {"tool1": {"shape": "flat_bottom", "tool_id": 1, "diameter": 6, "feed": 300,
                            "spindle": {"speed": 1200, "spin_up_enabled": False}}},
        "processes": {"proc1": {"strategy": "slice", "path_pattern": "grid", "overlap": 0.1,
                                "step_down": 1.0, "grid_direction": "x",
                                "milling_style": "ignore"}},
        "bounds": {"bounds1": {"specification": "margins", "reference_models": ["model1"],
                               "lower": {"x": "5%", "y": "5%", "z": 0},
                               "upper": {"x": "5%", "y": "5%", "z": 2}}},
        "tasks": {"task1": {"type": "milling", "tool": "tool1", "process": "proc1",
                            "bounds": "bounds1", "collision_models": ["model1"]}},
        "toolpaths": {"tp1": {"source": {"type": "task", "item": "task1"}}},
        "export_settings": {"es1": {"gcode": {"safety_height": 20}}},
        "exports": {"export1": {"source": {"type": "toolpath", "items": ["tp1"]},
                                "format": {"type": "gcode", "dialect": "linuxcnc",
                                           "export_settings": "es1"}}},
    }
    response = client.post(
        "/api/projects/import-yaml",
        files={"file": ("flow.yml", yaml.safe_dump(yaml_data), "application/x-yaml")})
    assert response.status_code == 201, response.text
    project_id = response.json()["id"]
    response = client.post("/api/projects/{}/toolpaths/tp1/generate".format(project_id))
    assert response.json()["status"] == "completed"
    response = client.post("/api/projects/{}/exports/export1/run".format(project_id))
    assert response.json()["status"] == "completed"
    download = client.get("/api/projects/{}/exports/export1/download".format(project_id))
    assert download.text == REFERENCE_GCODE
    bad = client.post("/api/projects/import-yaml",
                      files={"file": ("bad.yml", b"tools: [not-a-mapping", "application/x-yaml")})
    assert bad.status_code == 400


def test_project_crud_and_revision(client):
    project = client.post("/api/projects", json={"name": "empty"}).json()
    project_id = project["id"]
    assert project["revision"] == 1
    assert project["doc"]["tools"] == {}
    update = client.put(
        "/api/projects/{}".format(project_id),
        json={"name": "renamed",
              "doc": {"tools": {"t": {"shape": "ball_nose", "radius": 1}}}})
    assert update.status_code == 200
    updated = update.json()
    assert updated["revision"] == 2
    assert updated["name"] == "renamed"
    assert updated["doc"]["tools"]["t"]["diameter"] == 2.0
    assert client.get("/api/projects").json()[0]["id"] == project_id
    assert client.delete("/api/projects/{}".format(project_id)).status_code == 204
    assert client.get("/api/projects/{}".format(project_id)).status_code == 404


def test_async_worker_process(tmp_path, monkeypatch):
    monkeypatch.delenv("CAM_SYNC_JOBS", raising=False)
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    with TestClient(create_app(data_dir=tmp_path / "async")) as client:
        asset = _upload_box(client)
        project_id = client.post(
            "/api/projects", json={"name": "box", "doc": _flow_doc(asset["id"])}).json()["id"]
        response = client.post("/api/projects/{}/toolpaths/tp1/generate".format(project_id))
        assert response.status_code == 202
        job_id = response.json()["id"]
        deadline = time.monotonic() + 60
        job = None
        while time.monotonic() < deadline:
            job = client.get("/api/jobs/{}".format(job_id)).json()
            if job["status"] in ("completed", "failed", "cancelled"):
                break
            time.sleep(0.1)
        assert job is not None
        assert job["status"] == "completed", job
        assert job["result"]["stats"]["move_count"] == len(REFERENCE_JSON["moves"])
        stored = client.get("/api/projects/{}/toolpaths/tp1/result".format(project_id))
        assert stored.status_code == 200


def test_project_model_geometry_with_transformations(client):
    asset = _upload_box(client)
    doc = _flow_doc(asset["id"])
    doc["models"]["model_shifted"] = {
        "source": {"type": "copy", "original": "model1"},
        "transformations": [
            {"action": "shift", "shift_target": "distance", "axes": [10, 0, 0]},
        ],
    }
    project_id = client.post(
        "/api/projects", json={"name": "box", "doc": doc}).json()["id"]
    response = client.get("/api/projects/{}/models/model1/geometry".format(project_id))
    assert response.status_code == 200
    payload = response.json()
    assert payload["kind"] == "trimesh"
    assert len(payload["triangles"]) == 12
    shifted = client.get(
        "/api/projects/{}/models/model_shifted/geometry".format(project_id)).json()
    assert len(shifted["triangles"]) == 12
    assert shifted["bounds"]["min"][0] > payload["bounds"]["min"][0] + 9
    assert client.get(
        "/api/projects/{}/models/nope/geometry".format(project_id)).status_code == 404
