"""API smoke tests for the FastAPI application."""

import json
import sqlite3

from fastapi.testclient import TestClient

from cam.api.app import create_app


def test_health(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_engine_info(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.get("/api/engine/info")
    assert response.status_code == 200
    body = response.json()
    assert set(body["cutter_shapes"]) == {"flat_bottom", "ball_nose", "torus"}
    assert body["cutter_classes"]["flat_bottom"] == "CylindricalCutter"
    assert set(body["strategies"]) == {"slice", "contour", "surface", "engrave"}
    assert set(body["importers"]) == {"stl", "dxf", "svg"}


def test_legacy_project_documents_get_default_collections(tmp_path):
    app = create_app(data_dir=tmp_path / "data")
    client = TestClient(app)
    created = client.post("/api/projects", json={"name": "legacy", "doc": {"models": {}}})
    assert created.status_code == 201
    project_id = created.json()["id"]
    store = app.state.store
    expected_keys = ("models", "tools", "materials", "machines", "processes", "bounds",
                     "stock", "tasks", "toolpaths", "programs", "export_settings",
                     "exports")
    conn = sqlite3.connect(str(store.db_path))
    try:
        # project stored before several collections existed
        conn.execute("UPDATE projects SET data = ? WHERE id = ?",
                     (json.dumps({"models": {}, "tools": {}}), project_id))
        conn.commit()
    finally:
        conn.close()
    response = client.get("/api/projects/{}".format(project_id))
    assert response.status_code == 200
    doc = response.json()["doc"]
    for key in expected_keys:
        assert key in doc
        assert doc[key] == {}
    # even a partially invalid legacy document stays loadable and gains defaults
    conn = sqlite3.connect(str(store.db_path))
    try:
        broken = {"models": {}, "tools": {"bad": {"shape": "nope"}}}
        conn.execute("UPDATE projects SET data = ? WHERE id = ?",
                     (json.dumps(broken), project_id))
        conn.commit()
    finally:
        conn.close()
    response = client.get("/api/projects/{}".format(project_id))
    assert response.status_code == 200
    doc = response.json()["doc"]
    assert doc["programs"] == {}
    assert doc["machines"] == {}
    assert "bad" in doc["tools"]


def test_frontend_static_serving(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!doctype html><title>PyCAM Web</title>")
    monkeypatch.setenv("CAM_STATIC_DIR", str(tmp_path))
    client = TestClient(create_app(data_dir=tmp_path / "data"))
    response = client.get("/")
    assert response.status_code == 200
    assert "PyCAM Web" in response.text
    # API routes still take precedence over the static mount
    assert client.get("/api/health").json()["status"] == "ok"
