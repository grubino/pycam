"""Phase 5 tests: persisted simulations, job-backed sim/report, YAML export, job recovery."""

from __future__ import annotations

import os
import time

import pytest
import yaml
from fastapi.testclient import TestClient
from test_simulation import _create_and_generate, _surface_doc, _write_box_stl

from cam.api.app import create_app
from cam.domain import ProjectDoc
from cam.errors import AbortOperationException
from cam.jobs import execute_job
from cam.storage import Store
import cam.simulation_service as simulation_service


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def _project_client(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    project_id = _create_and_generate(client, _surface_doc(stl))
    return project_id, stl


def test_simulation_persisted_reused_and_invalidated(client, tmp_path, monkeypatch):
    project_id, stl = _project_client(client, tmp_path)
    payload = {"toolpath": "tp1", "stock": "stock1"}
    sim_url = "/api/projects/{}/toolpaths/tp1/simulation".format(project_id)
    assert client.get(sim_url).status_code == 204

    first = client.post("/api/projects/{}/simulate".format(project_id), json=payload)
    assert first.status_code == 200, first.text
    result = first.json()
    stored = client.get(sim_url)
    assert stored.status_code == 200, stored.text
    assert stored.json() == result

    # A repeated request with identical inputs is served from persistence.
    original_simulate = simulation_service.simulate_toolpath

    def unexpected(*args, **kwargs):
        raise AssertionError("simulation should have been reused")

    monkeypatch.setattr(simulation_service, "simulate_toolpath", unexpected)
    second = client.post("/api/projects/{}/simulate".format(project_id), json=payload)
    assert second.status_code == 200
    assert second.json() == result
    reports = client.post(
        "/api/projects/{}/reports/verification?format=json".format(project_id),
        json=payload)
    assert reports.status_code == 200
    assert reports.json()["report_type"] == "verification"

    # Changing the stock definition bumps revision -> stored simulation invalid.
    project = client.get("/api/projects/{}".format(project_id)).json()
    doc = project["doc"]
    doc["stock"]["stock1"]["upper"]["z"] = 2
    updated = client.put("/api/projects/{}".format(project_id), json={"doc": doc})
    assert updated.status_code == 200
    assert client.get(sim_url).status_code == 204

    # Restore the real simulation function and recompute with new stock.
    monkeypatch.setattr(simulation_service, "simulate_toolpath", original_simulate)
    recomputed = client.post("/api/projects/{}/simulate".format(project_id), json=payload)
    assert recomputed.status_code == 200
    assert recomputed.json()["bounds"]["max"][2] == 7.0
    assert client.get(sim_url).status_code == 200

    # Regenerating the toolpath drops its persisted simulation.
    regenerate = client.post("/api/projects/{}/toolpaths/tp1/generate".format(project_id))
    assert regenerate.json()["status"] == "completed"
    assert client.get(sim_url).status_code == 204
    assert client.post("/api/projects/{}/simulate".format(project_id),
                       json=payload).status_code == 200
    assert client.get(sim_url).status_code == 200

    # Changing the source file changes the fingerprint without a project save.
    stl.write_bytes(stl.read_bytes() + b"\0" * 20)
    bumped = time.time() + 5
    os.utime(stl, (bumped, bumped))
    assert client.get(sim_url).status_code == 204

    # Different simulation parameters compute and persist a new result.
    strict = client.post("/api/projects/{}/simulate".format(project_id),
                         json={**payload, "tolerance": 0.1})
    assert strict.status_code == 200
    assert strict.json()["verification"]["tolerance"] == 0.1
    assert client.get(sim_url).json()["verification"]["tolerance"] == 0.1


def test_simulation_and_report_jobs(client, tmp_path, monkeypatch):
    project_id, _ = _project_client(client, tmp_path)
    store = client.app.state.store
    payload = {"toolpath": "tp1", "stock": "stock1"}
    sim_url = "/api/projects/{}/toolpaths/tp1/simulation".format(project_id)
    simulate_url = "/api/projects/{}/simulate?async=true".format(project_id)

    response = client.post(simulate_url, json=payload)
    assert response.status_code == 202, response.text
    job = response.json()
    assert job["kind"] == "simulate_toolpath"
    assert job["status"] == "completed"
    assert job["result"]["toolpath"] == "tp1"
    assert job["result"]["stock"] == "stock1"
    assert job["result"]["reused"] is False
    assert job["result"]["verification"]["passed"] is True
    stored = client.get(sim_url)
    assert stored.status_code == 200
    assert stored.json()["stats"] == job["result"]["stats"]

    response = client.post(simulate_url, json=payload)
    assert response.status_code == 202
    assert response.json()["result"]["reused"] is True

    original_simulate = simulation_service.simulate_toolpath

    def unexpected(*args, **kwargs):
        raise AssertionError("stored simulation should be reused")

    monkeypatch.setattr(simulation_service, "simulate_toolpath", unexpected)
    report_url = "/api/projects/{}/reports/verification".format(project_id)
    response = client.post(report_url + "?format=html&async=true", json=payload)
    assert response.status_code == 202, response.text
    report_job = response.json()
    assert report_job["kind"] == "verification_report"
    assert report_job["status"] == "completed"
    report_result = report_job["result"]
    assert report_result["reused_simulation"] is True
    assert report_result["format"] == "html"
    assert report_result["report_id"] == report_job["id"]
    assert report_result["filename"] == "simproj_tp1_verification.html"
    assert report_result["size"] > 0
    download_url = "/api/projects/{}/reports/{}/download".format(
        project_id, report_job["id"])
    download = client.get(download_url)
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/html")
    assert "simproj_tp1_verification.html" in download.headers["content-disposition"]
    assert "Verification Report" in download.text
    assert "PASS" in download.text
    assert client.get("/api/projects/{}/reports/missing/download".format(
        project_id)).status_code == 404

    # A different tolerance does not match the stored simulation -> fresh run.
    monkeypatch.setattr(simulation_service, "simulate_toolpath", original_simulate)
    calls = []

    def spy(*args, **kwargs):
        calls.append(1)
        return original_simulate(*args, **kwargs)

    monkeypatch.setattr(simulation_service, "simulate_toolpath", spy)
    response = client.post(report_url + "?format=json&async=true",
                           json={**payload, "tolerance": 0.1})
    assert response.status_code == 202, response.text
    strict_job = response.json()
    assert strict_job["result"]["reused_simulation"] is False
    assert strict_job["result"]["filename"] == "simproj_tp1_verification.json"
    assert calls == [1]
    strict_download = client.get("/api/projects/{}/reports/{}/download".format(
        project_id, strict_job["id"]))
    assert strict_download.status_code == 200
    assert strict_download.json()["simulation"]["verification"]["tolerance"] == 0.1

    # A cancelled job must not persist simulation or report files.
    store.delete_simulation(project_id, "tp1")
    cancelled = store.create_job("simulate_toolpath", project_id)
    store.update_job(cancelled["id"], status="cancelled", message="Cancelled")
    with pytest.raises(AbortOperationException):
        execute_job(store, "simulate_toolpath",
                    {"project_id": project_id, **payload}, job_id=cancelled["id"])
    assert store.get_simulation(project_id, "tp1") is None

    cancelled_report = store.create_job("verification_report", project_id)
    store.update_job(cancelled_report["id"], status="cancelled", message="Cancelled")
    with pytest.raises(AbortOperationException):
        execute_job(store, "verification_report",
                    {"project_id": project_id, "format": "html", **payload},
                    job_id=cancelled_report["id"])
    assert store.get_simulation(project_id, "tp1") is None
    assert not store.report_file_path(
        project_id, cancelled_report["id"], ".html").exists()


def test_project_yaml_export_roundtrip(client):
    created = client.post("/api/projects", json={"template": "aluminum_rough_finish"})
    assert created.status_code == 201
    project = created.json()
    response = client.get("/api/projects/{}/export-yaml".format(project["id"]))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-yaml")
    assert response.headers["content-disposition"].endswith('.yaml"')
    exported = yaml.safe_load(response.text)
    exported_doc = ProjectDoc.model_validate(exported)
    expected_doc = ProjectDoc.model_validate(project["doc"])
    assert exported_doc.model_dump(mode="json") == expected_doc.model_dump(mode="json")
    reimport = client.post("/api/projects/import-yaml", files={
        "file": ("roundtrip.yaml", response.content, "application/x-yaml")})
    assert reimport.status_code == 201, reimport.text
    assert reimport.json()["name"] == "roundtrip"
    imported_doc = ProjectDoc.model_validate(reimport.json()["doc"])
    assert imported_doc.model_dump(mode="json") == expected_doc.model_dump(mode="json")
    assert client.get("/api/projects/missing/export-yaml").status_code == 404


def test_startup_reconciles_orphaned_jobs(tmp_path):
    store = Store(tmp_path / "cam.db", tmp_path)
    queued = store.create_job("simulate_toolpath", "p1")
    running = store.create_job("verification_report", "p1")
    store.update_job(running["id"], status="running", progress=40.0, message="Working")
    completed = store.create_job("generate_toolpath", "p1")
    store.update_job(completed["id"], status="completed", progress=100.0,
                     message="Completed", result={"toolpath": "tp1"})
    cancelled = store.create_job("run_export", "p1")
    store.update_job(cancelled["id"], status="cancelled", message="Cancelled")

    create_app(store=store)

    for job_id in (queued["id"], running["id"]):
        job = store.get_job(job_id)
        assert job["status"] == "failed"
        assert job["message"] == "Interrupted"
        assert "server restarted" in job["error"]
    assert store.get_job(completed["id"])["status"] == "completed"
    assert store.get_job(cancelled["id"])["status"] == "cancelled"


def test_job_retention_pruning(tmp_path):
    store = Store(tmp_path / "cam.db", tmp_path)
    active = store.create_job("simulate_toolpath", "p1")
    terminal = []
    for _ in range(5):
        job = store.create_job("run_export", "p1")
        store.update_job(job["id"], status="completed", progress=100.0,
                         message="Completed", result={"ok": True})
        terminal.append(job["id"])
    removed = store.prune_jobs(keep=2)
    assert removed == 3
    assert store.get_job(active["id"])["status"] == "queued"
    remaining = [store.get_job(job_id) for job_id in terminal]
    assert [job is not None for job in remaining] == [False, False, False, True, True]


def test_delete_project_cleans_simulations_reports_and_jobs(client, tmp_path):
    project_id, _ = _project_client(client, tmp_path)
    payload = {"toolpath": "tp1", "stock": "stock1"}
    assert client.post("/api/projects/{}/simulate".format(project_id),
                       json=payload).status_code == 200
    store = client.app.state.store
    assert store.get_simulation(project_id, "tp1") is not None
    report_job = client.post(
        "/api/projects/{}/reports/verification?format=html&async=true".format(project_id),
        json=payload).json()
    report_path = store.report_file_path(project_id, report_job["id"], ".html")
    assert report_path.exists()
    deleted = client.delete("/api/projects/{}".format(project_id))
    assert deleted.status_code == 204
    assert store.get_simulation(project_id, "tp1") is None
    assert store.get_job(report_job["id"]) is None
    assert not report_path.exists()
    assert client.get("/api/projects/{}".format(project_id)).status_code == 404
    assert client.get("/api/projects/{}/reports/{}/download".format(
        project_id, report_job["id"])).status_code == 404
