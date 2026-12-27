"""Phase 7 job-history pruning/clear and library export/import tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cam.api.app import create_app

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def _make_report_job(store, project_id, job_id=None):
    job = store.create_job("verification_report", project_id)
    store.update_job(
        job["id"], status="completed", progress=100.0, message="Completed",
        result={"project_id": project_id, "format": "html",
                "report_id": job["id"], "filename": "report.html"})
    path = store.report_file_path(project_id, job["id"], ".html")
    path.write_text("<html>report</html>", encoding="utf-8")
    return job, path


def test_job_history_pagination_clear_and_prune_cleanup(client):
    project = client.post("/api/projects", json={"name": "jobs"}).json()
    project_id = project["id"]
    store = client.app.state.store
    first, first_path = _make_report_job(store, project_id)
    second, second_path = _make_report_job(store, project_id)
    active = store.create_job("simulate_toolpath", project_id)
    assert first_path.exists() and second_path.exists()

    listed = client.get("/api/jobs?project_id={}&limit=2".format(project_id)).json()
    assert len(listed) == 2
    offset = client.get("/api/jobs?project_id={}&limit=1&offset=2".format(
        project_id)).json()
    assert len(offset) == 1

    cleared = client.post("/api/jobs/clear?project_id={}".format(project_id))
    assert cleared.status_code == 200
    assert cleared.json()["removed"] == 2
    assert not first_path.exists() and not second_path.exists()
    remaining = client.get("/api/jobs?project_id={}".format(project_id)).json()
    assert [job["id"] for job in remaining] == [active["id"]]

    # Terminal pruning also removes report files but keeps active jobs.
    old, old_path = _make_report_job(store, project_id)
    new, new_path = _make_report_job(store, project_id)
    removed = store.prune_jobs(keep=1)
    assert removed == 1
    assert not old_path.exists()
    assert new_path.exists()
    assert store.get_job(active["id"]) is not None
    assert store.get_job(new["id"]) is not None
    assert store.get_job(old["id"]) is None


def test_library_export_import_modes(client, tmp_path, monkeypatch):
    assert client.post("/api/library/machines", json={
        "name": "Shop Router",
        "data": {"work_area": {"x": 400, "y": 300, "z": 100}, "max_feed": 2000},
    }).status_code == 201
    assert client.post("/api/library/materials", json={
        "name": "Shop Plastic", "data": {"cutting_speed": 150, "chipload_factor": 0.02},
    }).status_code == 201
    assert client.post("/api/library/processes", json={
        "name": "Shop Surfacing", "data": {"strategy": "surface", "step_down": 0.4},
    }).status_code == 201
    doc = client.get("/api/library").json()["templates"]["wood_profile_grbl"]["doc"]
    assert client.post("/api/library/templates", json={
        "name": "Shop Wood", "description": "Wood setup", "doc": doc}).status_code == 201
    exported = client.get("/api/library/export").json()
    assert exported["version"] == 1
    assert {item["kind"] for item in exported["items"]} == {
        "machine", "material", "process", "template"}
    assert len(exported["items"]) == 4

    # Import into a separate data directory.
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    other = TestClient(create_app(data_dir=tmp_path / "other"))
    imported = other.post("/api/library/import", json={
        "version": 1, "mode": "skip", "items": exported["items"]})
    assert imported.status_code == 200, imported.text
    assert imported.json()["imported"] == 4
    library = other.get("/api/library").json()
    assert library["custom"]["machines"] == ["shop_router"]
    assert library["custom"]["templates"] == ["shop_wood"]
    assert library["templates"]["shop_wood"]["description"] == "Wood setup"

    skipped = other.post("/api/library/import", json={
        "mode": "skip", "items": exported["items"]}).json()
    assert skipped["skipped"] == 4 and skipped["imported"] == 0

    renamed = other.post("/api/library/import", json={
        "mode": "rename", "items": exported["items"]}).json()
    assert renamed["renamed"] == 4
    library = other.get("/api/library").json()
    assert "shop_router_2" in library["machines"]
    assert "shop_wood_2" in library["templates"]
    assert library["templates"]["shop_wood_2"]["name"] == "Shop Wood (2)"

    changed_items = json.loads(json.dumps(exported["items"]))
    for item in changed_items:
        if item["kind"] == "machine":
            item["data"]["max_feed"] = 1234
    replaced = other.post("/api/library/import", json={
        "mode": "replace", "items": changed_items}).json()
    assert replaced["replaced"] == 4
    assert other.get("/api/library").json()["machines"]["shop_router"]["max_feed"] == 1234

    invalid = other.post("/api/library/import", json={
        "mode": "skip", "items": [
            {"kind": "unknown", "name": "x", "data": {}},
            {"kind": "machine", "name": "Broken", "data": {"max_feed": 0}},
            "not-an-object",
        ]}).json()
    assert len(invalid["errors"]) == 3
