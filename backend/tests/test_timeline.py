"""Kinematics timeline tests: timing model and timeline API endpoints."""

import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cam.api.app import create_app
from cam.domain import MachineDef, ToolDef
from cam.errors import InvalidDataError
from cam.timeline import build_timeline

FIXTURES = Path(__file__).resolve().parent / "fixtures"

FEED = 600.0  # mm/min -> 10 mm/s
RAPID = 6000.0  # mm/min -> 100 mm/s


def _cut(x, y, z):
    return {"action": 0, "position": [x, y, z]}


def _rapid(x, y, z):
    return {"action": 1, "position": [x, y, z]}


def _safety():
    return {"action": 3}


def _setting(key, value):
    return {"action": 4, "key": key, "value": value}


def _payload(*steps, feed=FEED):
    return {"moves": [_setting("feedrate", feed), *steps], "stats": {}}


def test_constant_speed_cut_rapid_and_tool_change():
    machine = MachineDef(rapid_feed=RAPID, acceleration=None, tool_change_time=7.0)
    payload = _payload(
        _setting("select_tool", 1),
        _rapid(0, 0, 0),      # initial positioning: no travel time counted
        _cut(10, 0, 0),       # 10 mm at 10 mm/s -> 1.0 s
        _safety(),
        _cut(10, 10, 0),      # safety hop up/across/down at 100 mm/s
        _cut(20, 10, 0),      # 10 mm cut -> 1.0 s
        _rapid(20, 0, 0),     # 10 mm rapid -> 0.1 s
    )
    result = build_timeline("tp", payload, machine=machine, machine_name="m")
    assert result["machine"] == "m"
    assert result["tool_changes"] == 1
    assert result["tool_change_seconds"] == pytest.approx(7.0)
    assert result["cutting_seconds"] == pytest.approx(2.0)
    # safety hop: 2 mm up + 10 mm across + 2 mm down = 14 mm at 100 mm/s
    # plus a 10 mm rapid relocation = 24 mm at 100 mm/s -> 0.24 s
    assert result["rapid_seconds"] == pytest.approx(0.24)
    assert result["total_seconds"] == pytest.approx(9.24)
    assert result["distance"] == pytest.approx(44.0)
    assert result["move_count"] == 6
    assert result["safety_height"] == pytest.approx(2.0)
    assert result["safety_height_source"] == "derived"
    kinds = [segment["kind"] for segment in result["segments"]]
    assert kinds == ["tool_change", "cut", "rapid", "rapid", "rapid", "cut", "rapid"]
    tool_change = result["segments"][0]
    assert tool_change["from"] == [0.0, 0.0, 0.0]
    assert tool_change["to"] == [0.0, 0.0, 0.0]
    assert tool_change["duration"] == pytest.approx(7.0)
    # the safety hop retracts up to the derived safety height
    assert result["segments"][2]["to"] == [10.0, 0.0, 2.0]
    assert result["segments"][3]["to"] == [10.0, 10.0, 2.0]
    assert result["segments"][4]["to"] == [10.0, 10.0, 0.0]
    assert result["segments"][1]["feedrate"] == pytest.approx(FEED)


def test_safety_same_point_and_zero_length_moves_are_skipped():
    machine = MachineDef(rapid_feed=RAPID, acceleration=None, tool_change_time=0.0)
    payload = _payload(
        _cut(0, 0, 1),      # initial positioning
        _cut(10, 0, 1),     # 1.0 s cut
        _safety(),
        _cut(10, 0, 1),     # same point -> no safety hop
        _cut(10, 10, 1),    # 1.0 s cut
    )
    result = build_timeline("tp", payload, machine=machine)
    assert result["rapid_seconds"] == 0.0
    assert result["cutting_seconds"] == pytest.approx(2.0)
    assert result["tool_changes"] == 0
    assert [segment["kind"] for segment in result["segments"]] == ["cut", "cut"]


def test_safety_height_request_and_validation():
    machine = MachineDef(rapid_feed=RAPID, acceleration=None, tool_change_time=0.0)
    payload = _payload(_cut(0, 0, 1), _cut(5, 0, 1), _safety(),
                       _cut(5, 5, 1), _cut(10, 5, 1))
    custom = build_timeline("tp", payload, machine=machine, safety_height=10.0)
    assert custom["safety_height_source"] == "request"
    assert custom["safety_height"] == pytest.approx(10.0)
    hops = [segment for segment in custom["segments"] if segment["kind"] == "rapid"]
    assert len(hops) == 3
    assert hops[0]["duration"] == pytest.approx(9.0 / 100.0)
    assert hops[1]["duration"] == pytest.approx(5.0 / 100.0)
    assert hops[2]["duration"] == pytest.approx(9.0 / 100.0)
    assert hops[0]["from"] == [5.0, 0.0, 1.0]
    assert hops[2]["to"] == [5.0, 5.0, 1.0]
    with pytest.raises(InvalidDataError):
        build_timeline("tp", payload, machine=machine, safety_height=0.5)
    with pytest.raises(InvalidDataError):
        build_timeline("tp", {"moves": []}, machine=machine)


def test_trapezoidal_and_triangular_profiles():
    machine = MachineDef(rapid_feed=RAPID, acceleration=100.0, tool_change_time=0.0)
    # v = 100 mm/s (feed 6000 mm/min), a = 100 mm/s^2
    long_move = build_timeline(
        "tp", _payload(_cut(0, 0, 0), _cut(200, 0, 0), feed=6000.0), machine=machine)
    assert long_move["cutting_seconds"] == pytest.approx(200.0 / 100.0 + 100.0 / 100.0)
    assert long_move["rapid_seconds"] == 0.0
    short_move = build_timeline(
        "tp", _payload(_cut(0, 0, 0), _cut(20, 0, 0), feed=6000.0), machine=machine)
    expected_triangle = 2.0 * math.sqrt(20.0 / 100.0)
    assert short_move["cutting_seconds"] == pytest.approx(expected_triangle)
    constant = build_timeline(
        "tp", _payload(_cut(0, 0, 0), _cut(20, 0, 0), feed=6000.0),
        machine=MachineDef(rapid_feed=RAPID, acceleration=None, tool_change_time=0.0))
    assert constant["cutting_seconds"] == pytest.approx(20.0 / 100.0)


def test_corner_vs_collinear_lookahead():
    machine = MachineDef(rapid_feed=RAPID, acceleration=100.0, tool_change_time=0.0)
    collinear = build_timeline(
        "tp", _payload(_cut(0, 0, 0), _cut(20, 0, 0), _cut(40, 0, 0), feed=6000.0),
        machine=machine)
    corner = build_timeline(
        "tp", _payload(_cut(0, 0, 0), _cut(20, 0, 0), _cut(20, 20, 0), feed=6000.0),
        machine=machine)
    # collinear: junction speed = sqrt(2 * a * L) = 63.246 mm/s, each segment
    # accelerates up to the junction (0.6325 s per segment) -> 1.2649 s total
    assert collinear["total_seconds"] == pytest.approx(2.0 * math.sqrt(2.0 * 20.0 / 100.0))
    # 90 degree corner: junction speed drops to zero -> two rest-to-rest moves
    assert corner["total_seconds"] == pytest.approx(2.0 * 2.0 * math.sqrt(20.0 / 100.0))
    assert collinear["total_seconds"] < corner["total_seconds"]


def test_delay_dwell_and_block_splitting():
    machine = MachineDef(rapid_feed=RAPID, acceleration=100.0, tool_change_time=5.0)
    payload = _payload(
        _cut(0, 0, 0),
        _cut(20, 0, 0),       # 20 mm at 10 mm/s, a=100 -> 2.0 + 0.1 = 2.1 s
        _setting("delay", 2.5),
        _cut(20, 20, 0),      # separate motion block -> 2.1 s
    )
    result = build_timeline("tp", payload, machine=machine)
    assert result["dwell_seconds"] == pytest.approx(2.5)
    assert result["cutting_seconds"] == pytest.approx(4.2)
    assert result["total_seconds"] == pytest.approx(6.7)
    segments = result["segments"]
    assert [segment["kind"] for segment in segments] == ["cut", "dwell", "cut"]
    assert segments[0]["duration"] == pytest.approx(2.1)
    assert segments[1]["start"] == pytest.approx(2.1)
    assert segments[1]["end"] == pytest.approx(4.6)
    assert segments[1]["from"] == [20.0, 0.0, 0.0]
    assert segments[1]["to"] == [20.0, 0.0, 0.0]
    assert segments[2]["duration"] == pytest.approx(2.1)


def test_tool_info_and_defaults_without_machine():
    tool = ToolDef(shape="ball_nose", diameter=6, feed=300, flutes=2,
                   spindle={"speed": 1000, "spin_up_enabled": False})
    payload = _payload(_setting("select_tool", 1), _cut(0, 0, 0), _cut(10, 0, 0))
    result = build_timeline("tp", payload, tool=tool, tool_name="ball6")
    assert result["machine"] is None
    assert result["machine_params"] == {
        "rapid_feed": 5000.0, "acceleration": None, "tool_change_time": 0.0}
    assert result["tool"]["name"] == "ball6"
    assert result["tool"]["shape"] == "ball_nose"
    assert result["tool"]["radius"] == pytest.approx(3.0)
    assert result["tool"]["diameter"] == pytest.approx(6.0)
    assert result["tool_changes"] == 1
    assert result["tool_change_seconds"] == 0.0
    # zero-duration tool change events are omitted from the segments
    assert [segment["kind"] for segment in result["segments"]] == ["cut"]
    assert result["total_seconds"] == pytest.approx(result["cutting_seconds"])


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def _slice_doc(machine="desktop_router"):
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
                            "machine": machine}},
        "toolpaths": {"tp1": {"source": {"type": "task", "item": "task1"}}},
        "machines": {
            "desktop_router": {
                "work_area": {"x": 300, "y": 200, "z": 80},
                "work_origin": {"x": -150, "y": -100, "z": 0},
                "spindle_speed_min": 10000, "spindle_speed_max": 24000,
                "max_feed": 3000, "rapid_feed": 5000, "acceleration": 500,
                "tool_change_time": 10,
            },
            "bench_mill": {
                "work_area": {"x": 500, "y": 400, "z": 150},
                "work_origin": {"x": -150, "y": -100, "z": 0},
                "spindle_speed_min": 1000, "spindle_speed_max": 8000,
                "max_feed": 1500, "rapid_feed": 3000, "acceleration": 300,
                "tool_change_time": 20,
            },
            "vertical_mill": {
                "work_area": {"x": 1000, "y": 600, "z": 200},
                "work_origin": {"x": -150, "y": -100, "z": 0},
                "spindle_speed_min": 500, "spindle_speed_max": 12000,
                "max_feed": 6000, "rapid_feed": 15000, "acceleration": 1000,
                "tool_change_time": 8,
            },
            "tiny_mill": {
                "work_area": {"x": 2, "y": 2, "z": 2},
                "work_origin": {"x": 0, "y": 0, "z": 0},
                "spindle_speed_min": 0, "spindle_speed_max": 24000,
                "max_feed": 3000, "rapid_feed": 3000, "tool_change_time": 5,
            },
        },
    }


def _create_and_generate(client, doc):
    response = client.post("/api/projects", json={"name": "timeline", "doc": doc})
    assert response.status_code == 201, response.text
    project_id = response.json()["id"]
    response = client.post("/api/projects/{}/toolpaths/tp1/generate".format(project_id))
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "completed", response.text
    return project_id


def test_timeline_api_single_machine_and_defaults(client):
    project_id = _create_and_generate(client, _slice_doc())
    url = "/api/projects/{}/timeline".format(project_id)
    response = client.post(url, json={"toolpath": "tp1"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["machine"] == "desktop_router"
    assert result["machine_params"] == {
        "rapid_feed": 5000.0, "acceleration": 500.0, "tool_change_time": 10.0}
    assert result["tool"]["name"] == "tool1"
    assert result["tool"]["shape"] == "flat_bottom"
    assert result["tool"]["radius"] == pytest.approx(3.0)
    assert result["tools"]["1"]["name"] == "tool1"
    assert result["tool_changes"] == 1
    assert result["tool_change_seconds"] == pytest.approx(10.0)
    assert result["cutting_seconds"] > 5.0
    assert result["rapid_seconds"] > 0.1
    assert result["dwell_seconds"] == 0.0
    assert result["total_seconds"] == pytest.approx(
        result["cutting_seconds"] + result["rapid_seconds"]
        + result["dwell_seconds"] + result["tool_change_seconds"])
    assert result["safety_height"] == pytest.approx(8.1888, abs=1e-3)
    assert result["safety_height_source"] == "derived"
    kinds = {segment["kind"] for segment in result["segments"]}
    assert kinds == {"tool_change", "cut", "rapid"}
    assert result["segments"][0]["kind"] == "tool_change"
    cut_feedrates = {segment["feedrate"] for segment in result["segments"]
                     if segment["kind"] == "cut"}
    assert cut_feedrates == {300.0}
    bench = client.post(url, json={"toolpath": "tp1", "machine": "bench_mill"}).json()
    assert bench["machine"] == "bench_mill"
    assert bench["tool_change_seconds"] == pytest.approx(20.0)
    assert bench["total_seconds"] > result["total_seconds"] + 8.0
    assert client.post(url, json={"toolpath": "tp1", "safety_height": 30}).status_code == 200
    assert client.post(url, json={"toolpath": "tp1", "safety_height": 1}).status_code == 400
    assert client.post(url, json={"toolpath": "tp1", "machine": "missing"}).status_code == 400


def test_timeline_api_compare_machines(client):
    project_id = _create_and_generate(client, _slice_doc())
    url = "/api/projects/{}/timeline/compare".format(project_id)
    response = client.post(url, json={"toolpath": "tp1"})
    assert response.status_code == 200, response.text
    payload = response.json()
    results = {row["machine"]: row for row in payload["results"]}
    assert set(results) == {"desktop_router", "bench_mill", "vertical_mill", "tiny_mill"}
    for row in results.values():
        assert row["total_seconds"] == pytest.approx(
            row["cutting_seconds"] + row["rapid_seconds"]
            + row["dwell_seconds"] + row["tool_change_seconds"])
        assert row["tool_changes"] == 1
    assert results["desktop_router"]["fits"] is True
    assert results["bench_mill"]["fits"] is True
    assert results["vertical_mill"]["fits"] is True
    assert results["tiny_mill"]["fits"] is False
    tiny_axes = {(item["axis"], item["side"]) for item in results["tiny_mill"]["violations"]}
    assert {("x", "min"), ("y", "min"), ("z", "max")} <= tiny_axes
    assert results["vertical_mill"]["total_seconds"] < results["desktop_router"]["total_seconds"]
    assert results["desktop_router"]["total_seconds"] < results["bench_mill"]["total_seconds"]
    assert results["vertical_mill"]["tool_change_seconds"] == pytest.approx(8.0)
    assert results["bench_mill"]["tool_change_seconds"] == pytest.approx(20.0)
    subset = client.post(url, json={"toolpath": "tp1", "machines": ["tiny_mill"]}).json()
    assert [row["machine"] for row in subset["results"]] == ["tiny_mill"]
    assert client.post(url, json={"toolpath": "tp1", "machines": ["nope"]}).status_code == 400


def test_timeline_api_defaults_and_errors(client):
    doc = _slice_doc(machine=None)
    project_id = client.post("/api/projects", json={"name": "none", "doc": doc}).json()["id"]
    url = "/api/projects/{}/timeline".format(project_id)
    assert client.post(url, json={"toolpath": "tp1"}).status_code == 409
    assert client.post(url, json={"toolpath": "missing"}).status_code == 404
    response = client.post("/api/projects/{}/toolpaths/tp1/generate".format(project_id))
    assert response.json()["status"] == "completed"
    result = client.post(url, json={"toolpath": "tp1"}).json()
    assert result["machine"] is None
    assert result["machine_params"] == {
        "rapid_feed": 5000.0, "acceleration": None, "tool_change_time": 0.0}
    assert result["tool_changes"] == 1
    assert result["tool_change_seconds"] == 0.0
    assert {segment["kind"] for segment in result["segments"]} <= {"cut", "rapid"}
    assert result["total_seconds"] == pytest.approx(
        result["cutting_seconds"] + result["rapid_seconds"])
