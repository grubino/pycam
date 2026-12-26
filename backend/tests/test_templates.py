"""Project templates: library validation, API creation and generation smoke tests."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cam.api.app import create_app
from cam.domain import ProjectDoc
from cam.library import PROJECT_TEMPLATES, get_library, get_project_template

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def test_library_templates_validate_and_are_self_consistent():
    library = get_library()
    assert set(library["templates"]) == set(PROJECT_TEMPLATES)
    assert {"aluminum_rough_finish", "wood_profile_grbl", "steel_facing"} <= set(
        library["templates"])
    for template_id, template in library["templates"].items():
        assert template["name"]
        assert template["description"]
        assert template["notes"]
        doc = ProjectDoc.model_validate(template["doc"])
        assert doc.machines and doc.materials and doc.tools and doc.processes
        assert doc.bounds and doc.stock and doc.tasks and doc.toolpaths
        assert doc.programs and doc.export_settings and doc.exports
        for task in doc.tasks.values():
            assert task.collision_models == []
            assert task.tool in doc.tools
            assert task.process in doc.processes
            assert task.bounds in doc.bounds
            assert task.machine in doc.machines
        for toolpath in doc.toolpaths.values():
            assert toolpath.source.type == "task"
            assert toolpath.source.item in doc.tasks
        for program in doc.programs.values():
            assert program.items
            for item in program.items:
                assert item in doc.toolpaths
        for export_def in doc.exports.values():
            for item in export_def.source.items:
                assert item in doc.programs
        for stock in doc.stock.values():
            assert stock.material in doc.materials
        assert template_id in PROJECT_TEMPLATES
    # returned templates are deep copies
    copy = get_project_template("aluminum_rough_finish")
    copy["doc"]["tools"]["roughing_tool"]["feed"] = 1
    assert PROJECT_TEMPLATES["aluminum_rough_finish"]["doc"]["tools"][
        "roughing_tool"]["feed"] != 1


def test_create_project_from_template_api(client):
    response = client.post("/api/projects", json={"template": "wood_profile_grbl"})
    assert response.status_code == 201, response.text
    project = response.json()
    assert project["name"] == "Wood profiling (GRBL)"
    doc = project["doc"]
    assert doc["machines"]["grbl_router"]["dialect"] == "grbl"
    assert doc["exports"]["gcode"]["format"]["dialect"] == "grbl"
    assert project["revision"] == 1

    response = client.post(
        "/api/projects", json={"template": "steel_facing", "name": "Steel plate"})
    assert response.status_code == 201
    assert response.json()["name"] == "Steel plate"

    assert client.post("/api/projects", json={
        "template": "missing"}).status_code == 404
    assert client.post("/api/projects", json={
        "template": "steel_facing", "doc": {}}).status_code == 400

    response = client.post("/api/projects", json={})
    assert response.status_code == 201
    assert response.json()["name"] == "Untitled"
    assert response.json()["doc"]["tools"] == {}

    library = client.get("/api/library").json()
    assert list(library["templates"]) == list(PROJECT_TEMPLATES)


def test_project_templates_generate_and_verify(client):
    """After binding a model, every template generates and verifies cleanly."""
    for template_id in PROJECT_TEMPLATES:
        template = get_project_template(template_id)
        doc = template["doc"]
        doc["models"] = {"model1": {"source": {
            "type": "file", "location": str(FIXTURES / "Box0.stl")}}}
        for task in doc["tasks"].values():
            task["collision_models"] = ["model1"]
        response = client.post("/api/projects",
                               json={"name": template_id, "doc": doc})
        assert response.status_code == 201, response.text
        project_id = response.json()["id"]
        for toolpath_name in doc["toolpaths"]:
            response = client.post(
                "/api/projects/{}/toolpaths/{}/generate".format(
                    project_id, toolpath_name))
            assert response.status_code == 202, response.text
            job = response.json()
            assert job["status"] == "completed", job
        stock_name = next(iter(doc["stock"]))
        last_toolpath = list(doc["toolpaths"])[-1]
        response = client.post(
            "/api/projects/{}/reports/verification?format=json".format(project_id),
            json={"toolpath": last_toolpath, "stock": stock_name})
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["summary"]["passed"] is True, report["summary"]
        assert report["summary"]["verification_passed"] is True
        assert report["summary"]["machine_fits"] is True
