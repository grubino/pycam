"""Phase 6 tests: custom machine/material/process presets and project templates."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cam.api.app import create_app
from cam.domain import MachineDef, MaterialDef, ProcessDef, ProjectDoc
from cam.library import (PROCESS_PRESETS, PROJECT_TEMPLATES, get_library,
                         get_project_template)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def test_builtin_process_presets_validate():
    library = get_library()
    assert "roughing_zigzag" in library["processes"]
    assert library["custom"] == {
        "machines": [],
        "materials": [],
        "processes": [],
        "templates": [],
    }
    for preset in PROCESS_PRESETS.values():
        ProcessDef.model_validate(preset)
    for preset in library["machines"].values():
        MachineDef.model_validate(preset)
    for preset in library["materials"].values():
        MaterialDef.model_validate(preset)
    # custom items are merged without shadowing built-ins or mixing kinds
    merged = get_library([
        {"id": "shop_router", "kind": "machine", "name": "Shop Router",
         "data": {"max_feed": 1234}},
        {"id": "other_kind", "kind": "unknown", "name": "Ignored",
         "data": {"max_feed": 1}},
        {"id": "desktop_router", "kind": "machine", "name": "Shadow",
         "data": {"max_feed": 1}},
    ])
    assert merged["machines"]["shop_router"]["max_feed"] == 1234
    assert merged["machines"]["desktop_router"]["max_feed"] != 1
    assert "other_kind" not in merged["materials"]
    assert merged["custom"]["machines"] == ["shop_router"]


def test_custom_machine_material_process_presets_crud(client):
    response = client.post("/api/library/machines", json={
        "name": "Shop Router",
        "data": {
            "work_area": {"x": 420, "y": 300, "z": 120},
            "max_feed": 2600,
            "dialect": "grbl",
        },
    })
    assert response.status_code == 201, response.text
    machine = response.json()
    assert machine["id"] == "shop_router"
    assert machine["kind"] == "machine"
    assert machine["name"] == "Shop Router"
    assert machine["data"]["max_feed"] == 2600
    assert machine["data"]["dialect"] == "grbl"
    assert machine["data"]["work_area"]["x"] == 420

    response = client.post("/api/library/materials", json={
        "name": "Delrin",
        "data": {"cutting_speed": 180, "chipload_factor": 0.015, "description": "Acetal"},
    })
    assert response.status_code == 201, response.text
    assert response.json()["id"] == "delrin"

    response = client.post("/api/library/processes", json={
        "name": "Shop Surfacing",
        "data": {
            "strategy": "surface",
            "step_down": 0.4,
            "overlap": 0.25,
            "path_pattern": "grid",
            "grid_direction": "x",
        },
    })
    assert response.status_code == 201, response.text
    assert response.json()["id"] == "shop_surfacing"

    library = client.get("/api/library").json()
    assert library["machines"]["shop_router"]["max_feed"] == 2600
    assert library["materials"]["delrin"]["cutting_speed"] == 180
    assert library["processes"]["shop_surfacing"]["step_down"] == 0.4
    assert "surfacing" in library["processes"]
    assert library["custom"]["machines"] == ["shop_router"]
    assert library["custom"]["materials"] == ["delrin"]
    assert library["custom"]["processes"] == ["shop_surfacing"]

    # duplicate names/ids, built-in collisions, invalid payloads
    assert client.post("/api/library/machines", json={
        "name": "Shop Router", "data": {"max_feed": 2000}}).status_code == 409
    assert client.post("/api/library/machines", json={
        "name": "shop router", "data": {"max_feed": 2000}}).status_code == 409
    assert client.post("/api/library/machines", json={
        "name": "Desktop Router", "data": {"max_feed": 2000}}).status_code == 409
    assert client.post("/api/library/machines", json={
        "name": "   ", "data": {"max_feed": 2000}}).status_code == 400
    assert client.post("/api/library/machines", json={
        "name": "x" * 81, "data": {"max_feed": 2000}}).status_code == 400
    assert client.post("/api/library/machines", json={
        "name": "Broken", "data": {"max_feed": 0}}).status_code == 422
    assert client.post("/api/library/materials", json={
        "name": "Broken", "data": {"cutting_speed": 0}}).status_code == 422
    assert client.post("/api/library/processes", json={
        "name": "Broken", "data": {"strategy": "nope"}}).status_code == 422

    assert client.delete("/api/library/machines/shop_router").status_code == 204
    after = client.get("/api/library").json()
    assert "shop_router" not in after["machines"]
    assert after["custom"]["machines"] == []
    assert client.delete("/api/library/machines/shop_router").status_code == 404
    assert client.delete("/api/library/machines/desktop_router").status_code == 404
    assert client.delete("/api/library/materials/delrin").status_code == 204
    assert client.delete("/api/library/processes/shop_surfacing").status_code == 204


def test_custom_project_template_crud_and_creation(client):
    template = get_project_template("aluminum_rough_finish")
    doc = template["doc"]
    doc["tools"]["roughing_tool"]["feed"] = 1111
    response = client.post("/api/library/templates", json={
        "name": "Shop Aluminum",
        "description": "Our shop router setup",
        "notes": ["Bind a model after import."],
        "doc": doc,
    })
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["id"] == "shop_aluminum"
    assert created["kind"] == "template"
    assert created["data"]["name"] == "Shop Aluminum"
    assert created["data"]["description"] == "Our shop router setup"
    assert created["data"]["notes"] == ["Bind a model after import."]
    assert created["data"]["doc"]["tools"]["roughing_tool"]["feed"] == 1111
    ProjectDoc.model_validate(created["data"]["doc"])

    library = client.get("/api/library").json()
    assert "shop_aluminum" in library["templates"]
    assert library["custom"]["templates"] == ["shop_aluminum"]
    assert set(PROJECT_TEMPLATES) <= set(library["templates"])

    from_template = client.post("/api/projects", json={"template": "shop_aluminum"})
    assert from_template.status_code == 201, from_template.text
    project = from_template.json()
    assert project["name"] == "Shop Aluminum"
    assert project["doc"]["tools"]["roughing_tool"]["feed"] == 1111

    minimal = client.post("/api/library/templates", json={
        "name": "Bare Template",
        "doc": template["doc"],
    })
    assert minimal.status_code == 201
    assert minimal.json()["data"]["description"] == "Custom project template"
    assert minimal.json()["data"]["notes"] == []

    assert client.post("/api/library/templates", json={
        "name": "Shop Aluminum", "doc": doc}).status_code == 409
    assert client.post("/api/library/templates", json={
        "name": "Steel Facing", "doc": doc}).status_code == 409
    assert client.post("/api/library/templates", json={
        "name": "  ", "doc": doc}).status_code == 400
    assert client.post("/api/library/templates", json={
        "name": "Broken",
        "doc": {"tools": {"bad": {"shape": "nope"}}}}).status_code == 422

    assert client.delete("/api/library/templates/shop_aluminum").status_code == 204
    assert client.get("/api/library").json()["custom"]["templates"] == ["bare_template"]
    assert client.post("/api/projects", json={
        "template": "shop_aluminum"}).status_code == 404
    assert client.delete("/api/library/templates/shop_aluminum").status_code == 404
    assert client.delete("/api/library/templates/aluminum_rough_finish").status_code == 404


def test_custom_library_persists_across_app_instances(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    app = create_app(data_dir=tmp_path / "data")
    first = TestClient(app)
    assert first.post("/api/library/materials", json={
        "name": "Shop Plastic",
        "data": {"cutting_speed": 150, "chipload_factor": 0.02},
    }).status_code == 201
    doc = get_project_template("wood_profile_grbl")["doc"]
    assert first.post("/api/library/templates", json={
        "name": "Shop Wood", "doc": doc,
    }).status_code == 201

    # a new app using the same store still serves the persisted items
    second = TestClient(create_app(store=app.state.store))
    library = second.get("/api/library").json()
    assert "shop_plastic" in library["materials"]
    assert "shop_wood" in library["templates"]
    assert library["custom"]["materials"] == ["shop_plastic"]
    assert library["custom"]["templates"] == ["shop_wood"]
    created = second.post("/api/projects", json={"template": "shop_wood"})
    assert created.status_code == 201
    assert created.json()["doc"]["machines"]["grbl_router"]["dialect"] == "grbl"

