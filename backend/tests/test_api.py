"""API smoke tests for the FastAPI application."""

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


def test_frontend_static_serving(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!doctype html><title>PyCAM Web</title>")
    monkeypatch.setenv("CAM_STATIC_DIR", str(tmp_path))
    client = TestClient(create_app(data_dir=tmp_path / "data"))
    response = client.get("/")
    assert response.status_code == 200
    assert "PyCAM Web" in response.text
    # API routes still take precedence over the static mount
    assert client.get("/api/health").json()["status"] == "ok"
