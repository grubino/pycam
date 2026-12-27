"""Binary typed-array transport: container round-trip and API parity tests."""

from __future__ import annotations

import gzip
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_simulation import _create_and_generate, _surface_doc, _write_box_stl

from cam.api.app import create_app
from cam.api.geometry import clear_geometry_cache
from cam.binary_transport import (BINARY_MEDIA_TYPE, KIND_GEOMETRY, MAGIC, VERSION,
                                  decode_container, encode_container)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ROOT = FIXTURES.parents[2]
ACCEPT_BINARY = {"Accept": BINARY_MEDIA_TYPE}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    clear_geometry_cache()
    yield TestClient(create_app(data_dir=tmp_path / "data"))
    clear_geometry_cache()


def _content(response):
    if response.headers.get("content-encoding") == "gzip" and response.content[:4] != MAGIC:
        return gzip.decompress(response.content)
    return response.content


def test_container_roundtrip_and_validation():
    data = encode_container(KIND_GEOMETRY, {"kind": "test"}, [
        ("a", np.asarray([1, 2, 3], dtype="<f4")),
        ("b", np.asarray([4, 5], dtype="<u4")),
    ])
    assert data[:4] == MAGIC
    metadata, buffers = decode_container(data)
    assert metadata["kind"] == "test"
    assert buffers["kind"] == KIND_GEOMETRY
    assert buffers["a"].dtype == np.float32
    assert buffers["a"].tolist() == [1.0, 2.0, 3.0]
    assert buffers["b"].tolist() == [4, 5]
    assert len(metadata["buffers"]) == 2
    with pytest.raises(ValueError):
        decode_container(b"BAD!" + data[4:])
    with pytest.raises(ValueError):
        decode_container(data[:-1])
    with pytest.raises(ValueError):
        decode_container(data[:4] + bytes([VERSION + 1]) + data[5:])


def test_binary_geometry_matches_json(client, tmp_path, monkeypatch):
    import cam.api.geometry as geometry_module
    monkeypatch.setattr(geometry_module, "GZIP_MIN_BYTES", 64)
    stl = tmp_path / "box.stl"
    _write_box_stl(stl, 20, 20, 5)
    project = client.post("/api/projects", json={
        "name": "binary-geom",
        "doc": {"models": {"m": {"source": {"type": "file", "location": str(stl)}}}},
    }).json()
    url = "/api/projects/{}/models/m/geometry".format(project["id"])
    json_response = client.get(url)
    assert json_response.status_code == 200
    binary_response = client.get(url, headers=ACCEPT_BINARY)
    assert binary_response.status_code == 200, binary_response.text
    assert binary_response.headers["content-type"].startswith(BINARY_MEDIA_TYPE)
    assert binary_response.headers["etag"]
    metadata, buffers = decode_container(_content(binary_response))
    assert metadata["kind"] == "geometry"
    assert metadata["format"] == "trimesh"
    assert metadata["bounds"] == json_response.json()["bounds"]
    expected = np.asarray(json_response.json()["triangles"], dtype=np.float32).reshape(-1)
    actual = buffers["positions"]
    assert actual.dtype == np.float32
    assert actual.size == expected.size
    assert np.allclose(actual, expected, atol=1e-4)

    # ETag revalidation returns 304 without rebuilding the payload.
    cached = client.get(url, headers={**ACCEPT_BINARY, "If-None-Match":
                                      binary_response.headers["etag"]})
    assert cached.status_code == 304
    # JSON stays available for clients that do not request binary.
    assert client.get(url).headers["content-type"].startswith("application/json")
    gzipped = client.get(url, headers={**ACCEPT_BINARY, "Accept-Encoding": "gzip"})
    assert gzipped.headers.get("content-encoding") == "gzip"
    assert decode_container(_content(gzipped))[1]["positions"].size == expected.size


def test_binary_polygon_geometry_and_disable_switch(client, monkeypatch):
    svg = (ROOT / "examples" / "rectangle.svg").read_bytes()
    asset = client.post("/api/assets", files={
        "file": ("rectangle.svg", svg, "image/svg+xml")}).json()
    url = "/api/assets/{}/geometry".format(asset["id"])
    json_payload = client.get(url).json()
    response = client.get(url, headers=ACCEPT_BINARY)
    assert response.status_code == 200
    metadata, buffers = decode_container(_content(response))
    assert metadata["format"] == "polygon"
    assert metadata["polygon_count"] == len(json_payload["polygons"])
    assert buffers["closed"].dtype == np.uint8
    assert buffers["offsets"].size == metadata["polygon_count"] + 1
    monkeypatch.setenv("CAM_BINARY_TRANSPORT", "0")
    fallback = client.get(url, headers=ACCEPT_BINARY)
    assert fallback.headers["content-type"].startswith("application/json")


def test_binary_toolpath_backplot_and_simulation(client, tmp_path):
    stl = tmp_path / "box20.stl"
    _write_box_stl(stl, 20, 20, 5)
    project_id = _create_and_generate(client, _surface_doc(stl))
    result_url = "/api/projects/{}/toolpaths/tp1/result".format(project_id)
    json_result = client.get(result_url).json()
    response = client.get(result_url, headers=ACCEPT_BINARY)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(BINARY_MEDIA_TYPE)
    metadata, buffers = decode_container(_content(response))
    assert metadata["kind"] == "toolpath"
    assert metadata["stats"] == json_result["stats"]
    assert buffers["actions"].size == len(json_result["moves"])
    positions = buffers["positions"].reshape(-1, 3)
    for index, step in enumerate(json_result["moves"]):
        if step.get("position") is not None:
            assert np.allclose(positions[index], step["position"], atol=1e-4)

    gcode = "G0 X0 Y0 Z5\nG1 Z-1 F100\nG1 X10 Y5 F200\nG0 Z5\n"
    asset = client.post("/api/assets", files={
        "file": ("test.nc", gcode.encode("utf-8"), "text/plain")}).json()
    backplot_url = "/api/assets/{}/backplot".format(asset["id"])
    json_backplot = client.get(backplot_url).json()
    backplot_response = client.get(backplot_url, headers=ACCEPT_BINARY)
    assert backplot_response.status_code == 200
    metadata, buffers = decode_container(_content(backplot_response))
    assert metadata["kind"] == "backplot"
    assert metadata["asset_id"] == asset["id"]
    assert metadata["stats"] == json_backplot["stats"]
    assert metadata["summary"] == json_backplot["summary"]
    assert metadata["timeline"] == json_backplot["timeline"]
    assert buffers["actions"].size == len(json_backplot["moves"])
    assert set(metadata["extra_steps"][i]["index"]
               for i in range(len(metadata["extra_steps"]))) <= set(
        range(len(json_backplot["moves"])))

    simulation_url = "/api/projects/{}/toolpaths/tp1/simulation".format(project_id)
    assert client.post("/api/projects/{}/simulate".format(project_id), json={
        "toolpath": "tp1", "stock": "stock1"}).status_code == 200
    json_simulation = client.get(simulation_url).json()
    binary_simulation = client.get(simulation_url, headers=ACCEPT_BINARY)
    assert binary_simulation.status_code == 200
    metadata, buffers = decode_container(_content(binary_simulation))
    assert metadata["kind"] == "simulation"
    assert metadata["stats"] == json_simulation["stats"]
    assert metadata["verification"] == json_simulation["verification"]
    assert metadata["grid"] == json_simulation["grid"]
    assert np.allclose(buffers["heights"], np.asarray(json_simulation["heights"]),
                       atol=1e-3)

