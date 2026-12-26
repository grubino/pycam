"""Multi-tool program timeline and program domain validation tests."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from cam.api.app import create_app
from cam.domain import ExportSource, ProgramDef, ProjectDoc

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _program_doc():
    return {
        "models": {"model1": {"source": {"type": "file",
                                         "location": str(FIXTURES / "Box0.stl")}}},
        "tools": {
            "tool1": {"shape": "flat_bottom", "tool_id": 1, "diameter": 6,
                      "feed": 300, "flutes": 2,
                      "spindle": {"speed": 1200, "spin_up_enabled": False}},
            "tool2": {"shape": "ball_nose", "tool_id": 2, "diameter": 4,
                      "feed": 250, "flutes": 2,
                      "spindle": {"speed": 900, "spin_up_enabled": False}},
        },
        "processes": {"proc1": {"strategy": "slice", "path_pattern": "grid",
                                "overlap": 0.1, "step_down": 1.0,
                                "grid_direction": "x", "milling_style": "ignore"}},
        "bounds": {"bounds1": {"specification": "margins",
                               "reference_models": ["model1"],
                               "lower": {"x": "5%", "y": "5%", "z": 0},
                               "upper": {"x": "5%", "y": "5%", "z": 2}}},
        "machines": {
            "desktop_router": {"work_area": {"x": 300, "y": 200, "z": 80},
                               "work_origin": {"x": -150, "y": -100, "z": 0},
                               "spindle_speed_min": 10000, "spindle_speed_max": 24000,
                               "max_feed": 3000, "rapid_feed": 5000,
                               "acceleration": 500, "tool_change_time": 10},
            "bench_mill": {"work_area": {"x": 500, "y": 400, "z": 150},
                           "work_origin": {"x": -150, "y": -100, "z": 0},
                           "spindle_speed_min": 1000, "spindle_speed_max": 8000,
                           "max_feed": 1500, "rapid_feed": 3000,
                           "acceleration": 300, "tool_change_time": 20},
        },
        "tasks": {
            "task1": {"type": "milling", "tool": "tool1", "process": "proc1",
                      "bounds": "bounds1", "collision_models": ["model1"],
                      "machine": "desktop_router"},
            "task2": {"type": "milling", "tool": "tool2", "process": "proc1",
                      "bounds": "bounds1", "collision_models": ["model1"],
                      "machine": "desktop_router"},
        },
        "toolpaths": {
            "tp1": {"source": {"type": "task", "item": "task1"}},
            "tp2": {"source": {"type": "task", "item": "task2"}},
        },
        "programs": {
            "prog1": {"items": ["tp1", "tp2"], "comment": "two tools"},
            "empty": {"items": [], "comment": ""},
            "broken": {"items": ["tp1", "missing"], "comment": ""},
        },
    }


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def _url(project_id, program="prog1"):
    return "/api/projects/{}/programs/{}/timeline".format(project_id, program)


def test_program_timeline_api(client):
    response = client.post("/api/projects", json={"name": "programs",
                                                  "doc": _program_doc()})
    assert response.status_code == 201, response.text
    project_id = response.json()["id"]
    response = client.post(_url(project_id), json={})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["program"] == "prog1"
    assert result["items"] == ["tp1", "tp2"]
    assert result["toolpath"] == "prog1"
    assert result["machine"] == "desktop_router"
    assert result["tool"] is None
    assert set(result["tools"]) == {"1", "2"}
    assert result["tools"]["1"]["name"] == "tool1"
    assert result["tools"]["1"]["shape"] == "flat_bottom"
    assert result["tools"]["2"]["name"] == "tool2"
    assert result["tools"]["2"]["shape"] == "ball_nose"
    assert result["tool_changes"] == 2
    assert result["tool_change_seconds"] == pytest.approx(20.0)
    assert result["cutting_seconds"] > 5.0
    assert result["rapid_seconds"] > 0.1
    assert result["total_seconds"] == pytest.approx(
        result["cutting_seconds"] + result["rapid_seconds"]
        + result["dwell_seconds"] + result["tool_change_seconds"])
    tool_change_segments = [segment for segment in result["segments"]
                            if segment["kind"] == "tool_change"]
    assert [segment["tool_id"] for segment in tool_change_segments] == [1, 2]
    cut_tools = [segment["tool_id"] for segment in result["segments"]
                 if segment["kind"] == "cut"]
    assert cut_tools[0] == 1
    assert cut_tools[-1] == 2
    bench = client.post(_url(project_id), json={"machine": "bench_mill"}).json()
    assert bench["machine"] == "bench_mill"
    assert bench["tool_change_seconds"] == pytest.approx(40.0)
    assert bench["total_seconds"] > result["total_seconds"] + 15.0


def test_program_timeline_errors_and_domain_validation(client):
    response = client.post("/api/projects", json={"name": "programs",
                                                  "doc": _program_doc()})
    project_id = response.json()["id"]
    assert client.post(_url(project_id, "nope"), json={}).status_code == 404
    assert client.post(_url(project_id, "empty"), json={}).status_code == 400
    broken = client.post(_url(project_id, "broken"), json={})
    assert broken.status_code == 400
    assert "Unknown toolpath definition" in broken.json()["detail"]
    assert client.post(_url(project_id), json={"machine": "missing"}).status_code == 400
    assert client.post(_url(project_id), json={"safety_height": 1}).status_code == 400
    with pytest.raises(ValidationError):
        ProgramDef(items=["tp1", "  "])
    with pytest.raises(ValidationError):
        ExportSource(type="bogus", items=[])
    assert ExportSource(type="program", items=["prog1"]).items == ["prog1"]
    doc = ProjectDoc.model_validate(_program_doc())
    assert "prog1" in doc.programs
    assert doc.programs["prog1"].items == ["tp1", "tp2"]
