"""Caching, gzip and spatial-hash regression tests for Phase 4D performance."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import cam.api.geometry as geometry_module
from cam.api.app import create_app
from cam.engine.geometry.PointKdtree import PointKdtree
from cam.model_cache import cache_info, clear_model_cache, load_cached_model

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    geometry_module.clear_geometry_cache()
    clear_model_cache()
    yield TestClient(create_app(data_dir=tmp_path / "data"))
    geometry_module.clear_geometry_cache()
    clear_model_cache()


def test_geometry_cache_reuses_and_invalidates_project_models(client, tmp_path,
                                                              monkeypatch):
    stl = tmp_path / "box.stl"
    stl.write_bytes((FIXTURES / "Box0.stl").read_bytes())
    created = client.post("/api/projects", json={
        "name": "cache",
        "doc": {"models": {"m": {"source": {"type": "file", "location": str(stl)}}}},
    })
    project_id = created.json()["id"]
    calls = {"count": 0}
    original = geometry_module.geometry_bytes

    def counting(model):
        calls["count"] += 1
        return original(model)

    monkeypatch.setattr(geometry_module, "geometry_bytes", counting)
    url = "/api/projects/{}/models/m/geometry".format(project_id)
    first = client.get(url)
    assert first.status_code == 200, first.text
    bounds = first.json()["bounds"]
    assert calls["count"] == 1
    second = client.get(url)
    assert second.status_code == 200
    assert second.json() == first.json()
    assert calls["count"] == 1
    assert geometry_module.geometry_cache_info()["entries"] >= 1

    # Changing the transformation invalidates the response cache.
    doc = created.json()["doc"]
    doc["models"]["m"]["transformations"] = [{
        "action": "shift", "shift_target": "distance",
        "axes": {"x": 10, "y": 0, "z": 0},
    }]
    updated = client.put("/api/projects/{}".format(project_id), json={"doc": doc})
    assert updated.status_code == 200, updated.text
    shifted = client.get(url)
    assert shifted.status_code == 200, shifted.text
    assert shifted.json()["bounds"]["min"][0] == pytest.approx(bounds["min"][0] + 10)
    assert shifted.json()["bounds"]["max"][0] == pytest.approx(bounds["max"][0] + 10)
    assert calls["count"] == 2

    # Replacing the source file changes its fingerprint and reloads geometry.
    stl.write_bytes((FIXTURES / "Box0.stl").read_bytes() + b"\0" * 50)
    bumped = time.time() + 5
    os.utime(stl, (bumped, bumped))
    reloaded = client.get(url)
    assert reloaded.status_code == 200
    assert calls["count"] == 3


def test_asset_geometry_gzip_and_invalidation(client, monkeypatch):
    asset = client.post("/api/assets", files={
        "file": ("Box3.stl", (FIXTURES.parents[2] / "examples" / "Box3.stl").read_bytes(),
                 "model/stl")}).json()
    monkeypatch.setattr(geometry_module, "GZIP_MIN_BYTES", 64)
    geometry_module.clear_geometry_cache()
    url = "/api/assets/{}/geometry".format(asset["id"])
    gzipped = client.get(url, headers={"Accept-Encoding": "gzip"})
    assert gzipped.status_code == 200
    assert gzipped.headers.get("content-encoding") == "gzip"
    assert gzipped.headers.get("vary") == "Accept, Accept-Encoding"
    payload = gzipped.json()
    assert payload["kind"] == "trimesh"
    assert len(payload["triangles"]) == 128
    identity = client.get(url, headers={"Accept-Encoding": "identity"})
    assert identity.status_code == 200
    assert identity.headers.get("content-encoding") is None
    assert identity.json() == payload
    refused = client.get(url, headers={"Accept-Encoding": "gzip;q=0"})
    assert refused.headers.get("content-encoding") is None
    assert refused.json() == payload
    assert cache_info()["entries"] >= 1

    # Create a project using the asset, cache geometry, then delete the asset:
    # the project geometry request must not serve stale cached geometry.
    project = client.post("/api/projects", json={
        "name": "asset-ref",
        "doc": {"models": {"m": {"source": {"type": "asset", "asset_id": asset["id"]}}}},
    }).json()
    model_url = "/api/projects/{}/models/m/geometry".format(project["id"])
    assert client.get(model_url).status_code == 200
    assert client.delete("/api/assets/{}".format(asset["id"])).status_code == 204
    assert client.get(url).status_code == 404
    deleted = client.get(model_url)
    assert deleted.status_code == 400
    assert "Unknown asset" in deleted.json()["detail"]


def test_accepts_gzip_parsing():
    assert geometry_module.accepts_gzip("gzip") is True
    assert geometry_module.accepts_gzip("br, gzip;q=0.5") is True
    assert geometry_module.accepts_gzip("gzip;q=0") is False
    assert geometry_module.accepts_gzip("gzip;q=0, *;q=1") is False
    assert geometry_module.accepts_gzip("*") is True
    assert geometry_module.accepts_gzip("identity") is False
    assert geometry_module.accepts_gzip("") is False
    assert geometry_module.accepts_gzip("x-gzip") is True


def test_model_cache_fingerprints_and_concurrency(tmp_path):
    path = tmp_path / "model.stl"
    path.write_text("first")
    calls = []

    def loader():
        calls.append(1)
        time.sleep(0.03)
        return SimpleNamespace(name="model")

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: load_cached_model(path, loader), range(4)))
    assert len(calls) == 1
    assert len({id(item) for item in results}) == 1
    assert cache_info()["entries"] == 1
    assert load_cached_model(path, loader) is results[0]
    assert len(calls) == 1

    path.write_text("second-content")
    changed = load_cached_model(path, loader)
    assert changed is not results[0]
    assert len(calls) == 2
    clear_model_cache()
    assert cache_info()["entries"] == 0


def test_point_kdtree_spatial_hash_semantics():
    lookup = PointKdtree([], cutoff=3, cutoff_distance=1, tolerance=1e-5)
    origin = lookup.point(0.0, 0.0, 0.0)
    # squared distance 1e-6 < tolerance -> existing point
    assert lookup.point(0.001, 0.0, 0.0) is origin
    # squared distance 1.6e-5 > tolerance -> new point
    other = lookup.point(0.004, 0.0, 0.0)
    assert other != origin
    # negative coordinates map to the same spatial cells
    negative = lookup.point(-1.5, -2.5, -3.5)
    assert lookup.point(-1.5005, -2.5, -3.5) is negative
    # tolerance zero disables deduplication
    no_dedup = PointKdtree([], tolerance=0)
    no_dedup.point(0.0, 0.0, 0.0)
    no_dedup.point(0.0, 0.0, 0.0)
    assert no_dedup._count == 2
