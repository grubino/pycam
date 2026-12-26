"""Tests for the G-code parser and backplot asset endpoints."""

import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cam.api.app import create_app
from cam.errors import InvalidDataError
from cam.gcode import parse_gcode

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _motion_positions(parsed):
    return [
        step["position"]
        for step in parsed["moves"]
        if step["action"] in (0, 1, 2) and step.get("position")
    ]


def test_parse_linear_moves_modal_units_and_incremental():
    parsed = parse_gcode(
        "\n".join([
            "(header)",
            "G20 G90 G17",
            "G0 X1 Y1 Z0.5",
            "G1 Z-0.1 F10",
            "G1 X2 Y1",
            "G91 G1 X0.5",
            "G90",
            "M2",
            "G0 X10 Y10",
        ]),
        "inch.nc",
    )
    summary = parsed["summary"]
    assert summary["source_units"] == "inch"
    assert summary["rapid_moves"] == 1
    assert summary["cut_moves"] == 3
    assert summary["arc_count"] == 0
    assert summary["feedrates"] == [254.0]
    assert summary["warnings"] == []
    positions = _motion_positions(parsed)
    assert positions[0] == [0.0, 0.0, 0.0]
    assert positions[1] == [25.4, 25.4, 12.7]
    assert positions[2] == [25.4, 25.4, -2.54]
    assert positions[3] == pytest.approx([50.8, 25.4, -2.54])
    assert positions[4] == pytest.approx([63.5, 25.4, -2.54])
    # M2 ends the program: the trailing G0 X10 Y10 is not executed.
    assert len(positions) == 5
    assert parsed["stats"]["bounds"]["max"][0] == pytest.approx(63.5)
    assert parsed["timeline"]["total_seconds"] > 0
    assert parsed["timeline"]["segments"]


def test_parse_arcs_ij_and_radius():
    parsed = parse_gcode(
        "\n".join([
            "G21 G90 G17",
            "G0 X10 Y0",
            "G3 X0 Y10 I-10 J0 F600",
            "G0 X10 Y0",
            "G2 X0 Y10 R10",
        ]),
        "arcs.nc",
    )
    summary = parsed["summary"]
    assert summary["arc_count"] == 2
    assert summary["arc_segments"] > 4
    quarter = math.pi * 10.0 / 2.0
    # Each arc moves a quarter circle in opposite directions around a radius-10 center.
    assert summary["cut_distance"] == pytest.approx(2 * quarter, rel=0.02)
    positions = _motion_positions(parsed)
    assert positions[-1] == pytest.approx([0.0, 10.0, 0.0])
    # First arc (G3 with I/J) stays on the radius-10 circle around the origin.
    for point in positions[2:10]:
        radius = math.hypot(point[0], point[1])
        assert radius == pytest.approx(10.0, abs=0.1)
    # Second arc (G2 with R10) stays on the radius-10 circle around (10, 10).
    for point in positions[11:-1]:
        radius = math.hypot(point[0] - 10.0, point[1] - 10.0)
        assert radius == pytest.approx(10.0, abs=0.1)


def test_parse_full_circle_arc():
    parsed = parse_gcode(
        "\n".join([
            "G21 G90 G17",
            "G0 X10 Y0",
            "G2 I-10 J0 F600",
        ]),
        "circle.nc",
    )
    summary = parsed["summary"]
    assert summary["arc_count"] == 1
    assert summary["arc_segments"] >= 8
    circumference = 2 * math.pi * 10.0
    assert summary["cut_distance"] == pytest.approx(circumference, rel=0.01)
    assert _motion_positions(parsed)[-1] == pytest.approx([10.0, 0.0, 0.0])


def test_parse_tools_dwells_and_warnings():
    parsed = parse_gcode(
        "\n".join([
            "G21 G90",
            "(tool change: T2)",
            "M0",
            "G0 X0 Y0 Z5",
            "T3 M6",
            "G4 P1.5",
            "G4 S0.25",
            "G92 X1 Y1",
            "G28",
            "G38.2 X5",
            "N100 G1 X10 F300*42",
            "M98",
            "M2",
        ]),
        "tools.nc",
    )
    summary = parsed["summary"]
    assert summary["tools"] == [2, 3]
    assert summary["tool_count"] == 2
    assert summary["tool_changes"] == 2
    assert summary["dwell_count"] == 2
    assert parsed["timeline"]["dwell_seconds"] == pytest.approx(1.75)
    assert parsed["timeline"]["tool_changes"] == 2
    warnings = " ".join(summary["warnings"])
    assert "G92" in warnings
    assert "G28" in warnings
    assert "G38.2" in warnings
    assert "M98" in warnings
    # Ignored setup codes (G92/G28/G38.2) do not execute modal motion.
    assert summary["move_count"] == 2


def test_parse_rejects_program_without_motion():
    with pytest.raises(InvalidDataError):
        parse_gcode("G21 G90\nM3\nM2\n", "empty.nc")


def test_gcode_asset_upload_and_backplot_api(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path / "data"))
    gcode = (
        "G21\nG90\nG0 Z5\nG1 Z-1 F300\nG1 X10\n"
        "G2 X20 Y10 I0 J10\nT1 M6\nG0 X0 Y0\nM2\n"
    ).encode()
    response = client.post(
        "/api/assets", files={"file": ("job.nc", gcode, "text/plain")})
    assert response.status_code == 201, response.text
    asset = response.json()
    assert asset["kind"] == "gcode"
    meta = asset["meta"]
    assert meta["kind"] == "gcode"
    assert meta["move_count"] == 5
    assert meta["rapid_moves"] == 2
    assert meta["cut_moves"] == 2
    assert meta["arc_count"] == 1
    assert meta["tools"] == [1]
    assert meta["bounds"]["min"][2] == -1.0

    backplot = client.get("/api/assets/{}/backplot".format(asset["id"]))
    assert backplot.status_code == 200
    payload = backplot.json()
    assert payload["asset_id"] == asset["id"]
    assert payload["filename"] == "job.nc"
    assert payload["summary"]["warnings"] == []
    assert len(payload["moves"]) == payload["stats"]["step_count"]
    assert payload["timeline"]["total_seconds"] > 0
    assert payload["timeline"]["segments"]
    # G-code assets have no model geometry; missing assets have no backplot.
    assert client.get(
        "/api/assets/{}/geometry".format(asset["id"])).status_code == 400
    empty = client.post(
        "/api/assets", files={"file": ("empty.ngc", b"G21 G90\nM2\n", "text/plain")})
    assert empty.status_code == 400
    assert client.get("/api/assets/{}/backplot".format("missing")).status_code == 404


def test_backplot_rejects_model_asset(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path / "data"))
    content = (FIXTURES / "Box0.stl").read_bytes()
    asset = client.post(
        "/api/assets", files={"file": ("Box0.stl", content, "model/stl")}).json()
    assert client.get(
        "/api/assets/{}/backplot".format(asset["id"])).status_code == 400


def test_backplot_legacy_export_fixture(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path / "data"))
    content = (FIXTURES / "legacy_slice_reference.ngc").read_bytes()
    response = client.post(
        "/api/assets", files={"file": ("reference.ngc", content, "text/plain")})
    assert response.status_code == 201, response.text
    asset = response.json()
    assert asset["kind"] == "gcode"
    assert asset["meta"]["move_count"] > 10
    assert asset["meta"]["tool_count"] == 1
    backplot = client.get(
        "/api/assets/{}/backplot".format(asset["id"])).json()
    assert len(backplot["moves"]) > 10
    assert backplot["timeline"]["total_seconds"] > 0
