"""Heightmap material-removal simulation, verification and Phase 3 API tests."""

import struct
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cam.api.app import create_app

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ASSETS = Path(__file__).resolve().parent / "assets"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def _write_box_stl(path, sx, sy, sz):
    vertices = [
        (0, 0, 0), (sx, 0, 0), (sx, sy, 0), (0, sy, 0),
        (0, 0, sz), (sx, 0, sz), (sx, sy, sz), (0, sy, sz),
    ]
    faces = [
        (0, 3, 2), (0, 2, 1), (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
        (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7),
    ]
    with open(path, "wb") as handle:
        handle.write(b"box".ljust(80, b"\0"))
        handle.write(struct.pack("<I", len(faces)))
        for ia, ib, ic in faces:
            p1, p2, p3 = vertices[ia], vertices[ib], vertices[ic]
            ux, uy, uz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
            vx, vy, vz = p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]
            normal = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
            handle.write(struct.pack("<12fH", *normal, *p1, *p2, *p3, 0))


def _surface_doc(stl_path, machine="small_mill"):
    return {
        "models": {"model1": {"source": {"type": "file", "location": str(stl_path)}}},
        "tools": {"tool1": {"shape": "flat_bottom", "tool_id": 1, "diameter": 4,
                            "feed": 300, "flutes": 2,
                            "spindle": {"speed": 1200, "spin_up_enabled": False}}},
        "processes": {"proc1": {"strategy": "surface", "path_pattern": "grid",
                                "overlap": 0.1, "step_down": 1.0,
                                "grid_direction": "x", "milling_style": "ignore"}},
        "bounds": {"bounds1": {"specification": "margins",
                               "reference_models": ["model1"],
                               "lower": {"x": "5%", "y": "5%", "z": 0},
                               "upper": {"x": "5%", "y": "5%", "z": 0}}},
        "tasks": {"task1": {"type": "milling", "tool": "tool1", "process": "proc1",
                            "bounds": "bounds1", "collision_models": ["model1"],
                            "machine": machine}},
        "toolpaths": {"tp1": {"source": {"type": "task", "item": "task1"}}},
        "stock": {"stock1": {"material": "aluminum_6061",
                             "specification": "margins",
                             "reference_models": ["model1"],
                             "lower": {"x": "5%", "y": "5%", "z": 0},
                             "upper": {"x": "5%", "y": "5%", "z": 1}}},
        "materials": {"aluminum_6061": {"cutting_speed": 250,
                                        "chipload_factor": 0.008}},
        "machines": {
            "small_mill": {
                "work_area": {"x": 60, "y": 60, "z": 20},
                "work_origin": {"x": -10, "y": -10, "z": 0},
                "spindle_speed_min": 1000, "spindle_speed_max": 24000,
                "max_feed": 3000,
            },
            "tiny_mill": {
                "work_area": {"x": 10, "y": 10, "z": 4},
                "work_origin": {"x": 0, "y": 0, "z": 0},
                "spindle_speed_min": 0, "spindle_speed_max": 24000,
                "max_feed": 3000,
            },
        },
    }


def _slice_doc():
    return {
        "models": {"model1": {"source": {"type": "file",
                                         "location": str(FIXTURES / "Box0.stl")}}},
        "tools": {"tool1": {"shape": "flat_bottom", "tool_id": 1, "diameter": 6,
                            "feed": 300, "flutes": 2,
                            "spindle": {"speed": 1200, "spin_up_enabled": False}}},
        "processes": {"proc1": {"strategy": "slice", "path_pattern": "grid",
                                "overlap": 0.1, "step_down": 1.0,
                                "grid_direction": "x", "milling_style": "ignore"}},
        "bounds": {"bounds1": {"specification": "margins",
                               "reference_models": ["model1"],
                               "lower": {"x": "5%", "y": "5%", "z": 0},
                               "upper": {"x": "5%", "y": "5%", "z": 2}}},
        "tasks": {"task1": {"type": "milling", "tool": "tool1", "process": "proc1",
                            "bounds": "bounds1", "collision_models": ["model1"],
                            "machine": "desktop_router"}},
        "toolpaths": {"tp1": {"source": {"type": "task", "item": "task1"}}},
        "stock": {"stock1": {"material": "aluminum_6061",
                             "specification": "margins",
                             "reference_models": ["model1"],
                             "lower": {"x": "10%", "y": "10%", "z": 0},
                             "upper": {"x": "10%", "y": "10%", "z": 2}}},
        "materials": {"aluminum_6061": {"cutting_speed": 250,
                                        "chipload_factor": 0.008}},
        "machines": {"desktop_router": {
            "work_area": {"x": 300, "y": 200, "z": 80},
            "work_origin": {"x": -150, "y": -100, "z": 0},
            "spindle_speed_min": 10000, "spindle_speed_max": 24000,
            "max_feed": 3000}},
    }


def _create_and_generate(client, doc):
    response = client.post("/api/projects", json={"name": "simproj", "doc": doc})
    assert response.status_code == 201, response.text
    project_id = response.json()["id"]
    response = client.post("/api/projects/{}/toolpaths/tp1/generate".format(project_id))
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "completed", response.text
    return project_id


def _simulate(client, project_id, **overrides):
    payload = {"toolpath": "tp1", "stock": "stock1", **overrides}
    return client.post("/api/projects/{}/simulate".format(project_id), json=payload)


def test_simulation_surface_verification_passes(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    project_id = _create_and_generate(client, _surface_doc(stl))
    response = _simulate(client, project_id)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["toolpath"] == "tp1"
    assert result["stock"] == "stock1"
    assert result["material"] == "aluminum_6061"
    grid = result["grid"]
    assert grid["nx"] <= 180 and grid["ny"] <= 180
    assert len(result["heights"]) == grid["nx"] * grid["ny"]
    assert result["bounds"]["min"] == [-1.0, -1.0, 0.0]
    assert result["bounds"]["max"] == [21.0, 21.0, 6.0]
    stats = result["stats"]
    assert stats["stock_volume"] == pytest.approx(22 * 22 * 6, rel=1e-6)
    # the surfacing pass faces the 1 mm stock allowance from the top
    assert stats["removed_volume"] == pytest.approx(22 * 22 * 1, rel=0.05)
    assert stats["remaining_volume"] + stats["removed_volume"] == pytest.approx(
        stats["stock_volume"], rel=1e-6)
    assert stats["removed_percent"] == pytest.approx(16.67, abs=0.5)
    assert stats["min_z"] == pytest.approx(5.0, abs=1e-6)
    assert stats["max_z"] == pytest.approx(5.0, abs=1e-6)
    assert stats["cutting_moves"] > 0
    assert stats["samples"] > 0
    verification = result["verification"]
    assert verification["passed"] is True
    assert verification["gouge_samples"] == 0
    assert verification["leftover_samples"] == 0
    assert verification["max_gouge"] == 0
    assert verification["max_leftover"] == 0
    assert verification["models"] == ["model1"]
    assert verification["skipped_models"] == []
    assert verification["sample_count"] > 0
    assert verification["tolerance"] == 0.5
    assert verification["machine"]["machine"] == "small_mill"
    assert verification["machine"]["fits"] is True
    assert verification["machine"]["violations"] == []
    assert min(result["heights"]) == pytest.approx(5.0, abs=1e-4)
    assert max(result["heights"]) == pytest.approx(5.0, abs=1e-4)


def test_simulation_machine_check_and_validation_errors(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    project_id = _create_and_generate(client, _surface_doc(stl, machine="tiny_mill"))
    result = _simulate(client, project_id).json()
    machine = result["verification"]["machine"]
    assert machine["machine"] == "tiny_mill"
    assert machine["fits"] is False
    axes = {(violation["axis"], violation["side"]) for violation in machine["violations"]}
    assert {("x", "min"), ("x", "max"), ("y", "min"), ("y", "max"), ("z", "max")} <= axes
    override = _simulate(client, project_id, machine="small_mill").json()
    assert override["verification"]["machine"]["fits"] is True
    assert _simulate(client, project_id, stock="missing").status_code == 400
    assert _simulate(client, project_id, toolpath="missing").status_code == 404
    assert _simulate(client, project_id, tolerance=-1).status_code == 400
    assert _simulate(client, project_id, resolution=0).status_code == 400
    assert _simulate(client, project_id, machine="missing").status_code == 400


def test_simulation_requires_generated_toolpath(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    response = client.post("/api/projects", json={"name": "box", "doc": _surface_doc(stl)})
    project_id = response.json()["id"]
    response = _simulate(client, project_id)
    assert response.status_code == 409
    assert "not been generated" in response.json()["detail"]


def test_simulation_slice_leftover_depends_on_tolerance(client):
    project_id = _create_and_generate(client, _slice_doc())
    result = _simulate(client, project_id).json()
    stats = result["stats"]
    assert stats["removed_volume"] == pytest.approx(44.68, rel=0.1)
    assert stats["removed_percent"] == pytest.approx(28.57, abs=1.0)
    verification = result["verification"]
    assert verification["max_gouge"] == 0.0
    assert verification["max_leftover"] == pytest.approx(0.2318, abs=0.05)
    assert verification["passed"] is True
    assert verification["machine"]["fits"] is True
    strict = _simulate(client, project_id, tolerance=0.1).json()
    assert strict["verification"]["passed"] is False
    assert strict["verification"]["leftover_samples"] > 0
    assert strict["verification"]["gouge_samples"] == 0


def test_simulation_skips_2d_models_and_honours_model_selection(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    doc = _surface_doc(stl)
    doc["models"]["outline"] = {
        "source": {"type": "file", "location": str(ASSETS / "svg" / "rectangle.svg")}}
    project_id = _create_and_generate(client, doc)
    result = _simulate(client, project_id).json()
    verification = result["verification"]
    assert verification["models"] == ["model1"]
    assert verification["skipped_models"] == ["outline"]
    selected = _simulate(client, project_id, models=["model1"], tolerance=0.25).json()
    assert selected["verification"]["models"] == ["model1"]
    assert selected["verification"]["skipped_models"] == []
    assert selected["verification"]["tolerance"] == 0.25
    assert selected["verification"]["passed"] is True


def test_library_and_advisor_api(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    response = client.post("/api/projects", json={"name": "box", "doc": _surface_doc(stl)})
    project_id = response.json()["id"]
    library = client.get("/api/library")
    assert library.status_code == 200
    payload = library.json()
    assert "desktop_router" in payload["machines"]
    assert "aluminum_6061" in payload["materials"]
    assert payload["operations"] == ["engraving", "finishing", "roughing"]
    url = "/api/projects/{}/advisor".format(project_id)
    response = client.post(url, json={"tool": "tool1", "material": "aluminum_6061",
                                      "machine": "small_mill", "operation": "roughing"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["tool"] == "tool1"
    assert result["material"] == "aluminum_6061"
    assert result["machine"] == "small_mill"
    # 4 mm 2-flute aluminium: rpm = 1000*250/(pi*4), chip load = 0.008 * 4
    assert result["recommended"]["spindle_speed"] == pytest.approx(19894.4, abs=1.0)
    assert result["recommended"]["feed"] == pytest.approx(19894.4 * 2 * 0.032, abs=2.0)
    assert result["recommended"]["step_down"] == pytest.approx(2.0)
    assert result["recommended"]["plunge_feedrate"] == pytest.approx(
        result["recommended"]["feed"] * 0.4, abs=1.0)
    assert result["limits"]["spindle_clamped"] is False
    assert result["warnings"] == []
    assert client.post(url, json={"tool": "missing",
                                  "material": "aluminum_6061"}).status_code == 404
    assert client.post(url, json={"tool": "tool1",
                                  "material": "missing"}).status_code == 404
    assert client.post(url, json={"tool": "tool1", "material": "aluminum_6061",
                                  "machine": "missing"}).status_code == 404
    assert client.post(url, json={"tool": "tool1", "material": "aluminum_6061",
                                  "operation": "polishing"}).status_code == 400


def test_verification_report_json_and_html(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    project_id = _create_and_generate(client, _surface_doc(stl))
    renamed = client.put(
        "/api/projects/{}".format(project_id), json={"name": "box & <report>"})
    assert renamed.status_code == 200, renamed.text
    url = "/api/projects/{}/reports/verification".format(project_id)
    payload = {"toolpath": "tp1", "stock": "stock1"}

    response = client.post(url + "?format=json", json=payload)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["content-disposition"] == (
        'attachment; filename="box_report_tp1_verification.json"')
    report = response.json()
    assert report["report_type"] == "verification"
    assert report["report_version"] == 1
    assert report["application"]["name"] == "PyCAM Web"
    assert report["project"]["id"] == project_id
    assert report["project"]["name"] == "box & <report>"
    assert report["project"]["revision"] >= 1
    assert report["generated_at"]
    assert report["toolpath"]["name"] == "tp1"
    assert report["toolpath"]["stats"]["move_count"] > 0
    setup = report["setup"]
    assert setup["tool"]["name"] == "tool1"
    assert setup["tool"]["diameter"] == 4
    assert setup["tool"]["flutes"] == 2
    assert setup["process"]["strategy"] == "surface"
    assert setup["machine"]["name"] == "small_mill"
    assert setup["material"]["name"] == "aluminum_6061"
    assert report["stock"]["name"] == "stock1"
    assert report["stock"]["material"] == "aluminum_6061"
    assert report["stock"]["bounds"]["min"] == [-1.0, -1.0, 0.0]
    simulation = report["simulation"]
    assert "heights" not in simulation
    assert simulation["parameters"]["tolerance"] == 0.5
    assert simulation["parameters"]["models"] == ["model1"]
    assert simulation["verification"]["passed"] is True
    assert simulation["stats"]["removed_volume"] == pytest.approx(
        22 * 22 * 1, rel=0.05)
    assert report["summary"]["passed"] is True
    assert report["summary"]["verification_passed"] is True
    assert report["summary"]["machine_fits"] is True
    assert report["summary"]["warnings"] == []
    assert report["timeline"]["machine"] == "small_mill"
    assert report["timeline"]["total_seconds"] > 0
    assert report["timeline"]["cutting_seconds"] > 0

    html_response = client.post(url + "?format=html", json=payload)
    assert html_response.status_code == 200, html_response.text
    assert html_response.headers["content-type"].startswith("text/html")
    assert html_response.headers["content-disposition"] == (
        'attachment; filename="box_report_tp1_verification.html"')
    page = html_response.text
    assert "<!doctype html>" in page
    assert "<title>Verification Report — box &amp; &lt;report&gt;</title>" in page
    assert "box &amp; &lt;report&gt;" in page
    assert "box & <report>" not in page
    assert "PASSED" in page
    assert "FITS" in page
    assert "small_mill" in page
    assert "stock1" in page
    assert "Kinematics timeline" in page
    assert "Verification Report" in page


def test_verification_report_machine_warnings_and_validation(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    project_id = _create_and_generate(client, _surface_doc(stl, machine="tiny_mill"))
    url = "/api/projects/{}/reports/verification".format(project_id)
    response = client.post(url + "?format=json",
                           json={"toolpath": "tp1", "stock": "stock1"})
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["summary"]["verification_passed"] is True
    assert report["summary"]["machine_fits"] is False
    assert report["summary"]["passed"] is False
    assert any("work envelope exceeded" in warning
               for warning in report["summary"]["warnings"])
    html_response = client.post(url, json={"toolpath": "tp1", "stock": "stock1"})
    assert html_response.status_code == 200
    assert "EXCEEDS" in html_response.text
    assert "REVIEW REQUIRED" in html_response.text

    assert client.post(url, json={"toolpath": "missing",
                                  "stock": "stock1"}).status_code == 404
    assert client.post(url, json={"toolpath": "tp1",
                                  "stock": "missing"}).status_code == 400
    assert client.post(url, json={"toolpath": "tp1", "stock": "stock1",
                                  "tolerance": -1}).status_code == 400
    assert client.post(url, json={"toolpath": "tp1", "stock": "stock1",
                                  "resolution": 0}).status_code == 400
    assert client.post(url, json={"toolpath": "tp1", "stock": "stock1",
                                  "machine": "missing"}).status_code == 400
    assert client.post(url + "?format=pdf",
                       json={"toolpath": "tp1", "stock": "stock1"}).status_code == 422

    # no machine assigned -> machine check reported as not checked
    doc = _surface_doc(stl)
    doc["tasks"]["task1"].pop("machine")
    response = client.post("/api/projects", json={"name": "nomachine", "doc": doc})
    other_id = response.json()["id"]
    response = client.post("/api/projects/{}/toolpaths/tp1/generate".format(other_id))
    assert response.json()["status"] == "completed"
    report = client.post(
        "/api/projects/{}/reports/verification?format=json".format(other_id),
        json={"toolpath": "tp1", "stock": "stock1"}).json()
    assert report["summary"]["machine_fits"] is None
    assert report["summary"]["passed"] is True
    assert report["timeline"]["machine"] is None

    # report requires a generated toolpath
    fresh = client.post("/api/projects", json={"name": "fresh",
                                               "doc": _surface_doc(stl)}).json()["id"]
    response = client.post(
        "/api/projects/{}/reports/verification".format(fresh),
        json={"toolpath": "tp1", "stock": "stock1"})
    assert response.status_code == 409
    assert "not been generated" in response.json()["detail"]
