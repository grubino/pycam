"""Executor tests: golden parity with legacy PyCAM reference output."""

import json
import math
from pathlib import Path

import pytest

from cam.domain import ProjectDoc
from cam.executor import (ExecutionContext, ProgressReporter, resolve_bounds_box,
                          resolve_toolpath, run_export, serialize_toolpath)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def _single_process(monkeypatch):
    monkeypatch.setenv("CAM_MAX_CPUS", "1")


def _slice_project():
    data = {
        "models": {"model1": {"source": {"type": "file",
                                         "location": str(FIXTURES / "Box0.stl")}}},
        "tools": {"tool1": {"shape": "flat_bottom", "tool_id": 1, "diameter": 6, "feed": 300,
                            "spindle": {"speed": 1200, "spin_up_enabled": False}}},
        "processes": {"proc1": {"strategy": "slice", "path_pattern": "grid", "overlap": 0.1,
                                "step_down": 1.0, "grid_direction": "x",
                                "milling_style": "ignore"}},
        "bounds": {"bounds1": {"specification": "margins", "reference_models": ["model1"],
                               "lower": {"x": "5%", "y": "5%", "z": 0},
                               "upper": {"x": "5%", "y": "5%", "z": 2}}},
        "tasks": {"task1": {"type": "milling", "tool": "tool1", "process": "proc1",
                            "bounds": "bounds1", "collision_models": ["model1"]}},
        "toolpaths": {
            "tp1": {"source": {"type": "task", "item": "task1"}},
            "tp_shifted": {
                "source": {"type": "copy", "original": "tp1"},
                "transformations": [
                    {"action": "shift", "shift_target": "distance", "axes": [1.0, 0, 0]},
                ],
            },
        },
        "export_settings": {"es1": {"gcode": {"safety_height": 20}}},
        "exports": {"export1": {"source": {"type": "toolpath", "items": ["tp1"]},
                                "format": {"type": "gcode", "dialect": "linuxcnc",
                                           "export_settings": "es1"}}},
    }
    return ProjectDoc.model_validate(data)


def _context(project):
    return ExecutionContext(project=project, asset_resolver=lambda asset_id: "")


def test_slice_toolpath_matches_legacy_reference():
    ctx = _context(_slice_project())
    toolpath = resolve_toolpath(ctx, "tp1")
    payload = serialize_toolpath(toolpath)
    reference = json.loads((FIXTURES / "legacy_slice_reference.json").read_text())["tp1"]
    legacy_moves = reference["moves"]
    new_moves = [[step["action"], step["position"]] for step in payload["moves"]
                 if step["action"] in (0, 1, 2)]
    assert len(new_moves) == len(legacy_moves)
    for legacy_move, new_move in zip(legacy_moves, new_moves):
        assert legacy_move[0] == new_move[0]
        for legacy_value, new_value in zip(legacy_move[1], new_move[1]):
            assert math.isclose(legacy_value, new_value, abs_tol=1e-6)
    # distance and duration match legacy machine time estimation
    assert math.isclose(payload["stats"]["distance"], reference["distance_time"][0],
                        rel_tol=1e-9)
    assert math.isclose(payload["stats"]["duration_minutes"], reference["distance_time"][1],
                        rel_tol=1e-9)
    assert payload["stats"]["move_count"] == len(legacy_moves)


def test_export_gcode_matches_legacy_reference():
    ctx = _context(_slice_project())
    result = run_export(ctx, "export1")
    expected = (FIXTURES / "legacy_slice_reference.ngc").read_text()
    assert result.content.decode("utf-8") == expected
    assert result.filename == "export1.ngc"


def test_copy_and_shift_toolpath_transformation():
    ctx = _context(_slice_project())
    original = serialize_toolpath(resolve_toolpath(ctx, "tp1"))
    shifted = serialize_toolpath(resolve_toolpath(ctx, "tp_shifted"))
    original_moves = [m for m in original["moves"] if m["action"] in (0, 1, 2)]
    shifted_moves = [m for m in shifted["moves"] if m["action"] in (0, 1, 2)]
    assert len(original_moves) == len(shifted_moves)
    for old, new in zip(original_moves, shifted_moves):
        assert math.isclose(new["position"][0], old["position"][0] + 1.0, abs_tol=1e-6)
        assert math.isclose(new["position"][1], old["position"][1], abs_tol=1e-6)
        assert math.isclose(new["position"][2], old["position"][2], abs_tol=1e-6)


def test_bounds_absolute_with_tool_boundary_offsets():
    project = ProjectDoc.model_validate({
        "bounds": {
            "around": {"specification": "absolute",
                       "lower": {"x": 0, "y": 0, "z": 0},
                       "upper": {"x": 10, "y": 10, "z": 10},
                       "tool_boundary": "around"},
            "inside": {"specification": "absolute",
                       "lower": {"x": 0, "y": 0, "z": 0},
                       "upper": {"x": 10, "y": 10, "z": 10},
                       "tool_boundary": "inside"},
        }
    })
    ctx = _context(project)
    around = resolve_bounds_box(ctx, "around", 3.0, [], ProgressReporter())
    assert (around.minx, around.maxx) == (-3.0, 13.0)
    assert (around.miny, around.maxy) == (-3.0, 13.0)
    assert (around.minz, around.maxz) == (0.0, 10.0)
    inside = resolve_bounds_box(ctx, "inside", 3.0, [], ProgressReporter())
    assert (inside.minx, inside.maxx) == (3.0, 7.0)
    assert (inside.minz, inside.maxz) == (0.0, 10.0)
