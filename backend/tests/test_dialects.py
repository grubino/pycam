"""GCode dialect (LinuxCNC/GRBL/Marlin) and multi-tool program export tests."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cam.api.app import create_app
from cam.domain import ProjectDoc
from cam.errors import InvalidDataError
from cam.executor import ExecutionContext, run_export

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _multi_tool_doc():
    return {
        "models": {"model1": {"source": {"type": "file",
                                         "location": str(FIXTURES / "Box0.stl")}}},
        "tools": {
            "tool1": {"shape": "flat_bottom", "tool_id": 1, "diameter": 6,
                      "feed": 300, "flutes": 2,
                      "spindle": {"speed": 1200, "spin_up_enabled": True,
                                  "spin_up_delay": 1.5}},
            "tool2": {"shape": "flat_bottom", "tool_id": 2, "diameter": 4,
                      "feed": 250, "flutes": 2,
                      "spindle": {"speed": 900, "spin_up_enabled": True,
                                  "spin_up_delay": 0}},
        },
        "processes": {"proc1": {"strategy": "slice", "path_pattern": "grid",
                                "overlap": 0.1, "step_down": 1.0,
                                "grid_direction": "x", "milling_style": "ignore"}},
        "bounds": {"bounds1": {"specification": "margins",
                               "reference_models": ["model1"],
                               "lower": {"x": "5%", "y": "5%", "z": 0},
                               "upper": {"x": "5%", "y": "5%", "z": 2}}},
        "tasks": {
            "task1": {"type": "milling", "tool": "tool1", "process": "proc1",
                      "bounds": "bounds1", "collision_models": ["model1"]},
            "task2": {"type": "milling", "tool": "tool2", "process": "proc1",
                      "bounds": "bounds1", "collision_models": ["model1"]},
        },
        "toolpaths": {
            "tp1": {"source": {"type": "task", "item": "task1"}},
            "tp2": {"source": {"type": "task", "item": "task2"}},
        },
        "programs": {
            "prog1": {"items": ["tp1", "tp2"], "comment": "multi tool program"},
        },
        "export_settings": {"es1": {"gcode": {"safety_height": 20}}},
        "exports": {
            "linux": {"source": {"type": "program", "items": ["prog1"]},
                      "format": {"type": "gcode", "dialect": "linuxcnc",
                                 "export_settings": "es1"}},
            "grbl": {"source": {"type": "program", "items": ["prog1"]},
                     "format": {"type": "gcode", "dialect": "grbl",
                                "export_settings": "es1"}},
            "marlin": {"source": {"type": "program", "items": ["prog1"]},
                       "format": {"type": "gcode", "dialect": "marlin",
                                  "export_settings": "es1"}},
        },
    }


def _context(doc):
    project = ProjectDoc.model_validate(doc)
    return ExecutionContext(
        project=project,
        asset_resolver=lambda asset_id: (_ for _ in ()).throw(
            InvalidDataError("no assets")))


def test_program_export_all_dialects():
    ctx = _context(_multi_tool_doc())

    linux = run_export(ctx, "linux")
    assert linux.filename == "linux.ngc"
    assert linux.media_type == "text/plain"
    linux_text = linux.content.decode()
    assert "; multi tool program" in linux_text
    assert "T1 M6" in linux_text and "T2 M6" in linux_text
    assert linux_text.index("T1 M6") < linux_text.index("T2 M6")
    assert "F300" in linux_text and "F250" in linux_text
    assert "S1200" in linux_text and "S900" in linux_text
    assert "M3" in linux_text and "M5" in linux_text
    assert "G04 P1.5" in linux_text
    assert "G21" in linux_text
    assert "G40" in linux_text and "M2" in linux_text

    grbl = run_export(ctx, "grbl")
    assert grbl.filename == "grbl.nc"
    assert grbl.media_type == "text/plain"
    grbl_text = grbl.content.decode()
    grbl_lines = grbl_text.splitlines()
    assert grbl_lines[0] == "G17 (XY plane)"
    assert grbl_lines[1] == "G90 (absolute positioning)"
    assert grbl_lines[2] == "G94 (feed rate per minute)"
    assert "(multi tool program)" in grbl_lines
    assert "(tool change: T1)" in grbl_lines
    assert "(tool change: T2)" in grbl_lines
    assert grbl_lines.index("(tool change: T1)") < grbl_lines.index("(tool change: T2)")
    assert "M0 (pause for tool change)" in grbl_lines
    assert "G21 (metric)" in grbl_lines
    assert "S1200 (set spindle speed)" in grbl_lines
    assert "S900 (set spindle speed)" in grbl_lines
    assert "M3 (start spindle)" in grbl_lines
    assert "M5 (stop spindle)" in grbl_lines
    assert "G4 P1.5 (wait for 1.5 seconds)" in grbl_lines
    assert "F300 (set feedrate)" in grbl_lines
    assert "F250 (set feedrate)" in grbl_lines
    assert grbl_lines[-1] == "M2 (end program)"
    assert "G40" not in grbl_text
    assert "G49" not in grbl_text
    assert "G64" not in grbl_text
    assert "M6" not in grbl_text

    marlin = run_export(ctx, "marlin")
    assert marlin.filename == "marlin.gcode"
    assert marlin.media_type == "text/plain"
    marlin_text = marlin.content.decode()
    marlin_lines = marlin_text.splitlines()
    assert marlin_lines[0] == "G90 ; absolute positioning"
    assert "; multi tool program" in marlin_lines
    assert "; tool change: T1" in marlin_lines
    assert "; tool change: T2" in marlin_lines
    assert marlin_lines.index("; tool change: T1") < marlin_lines.index("; tool change: T2")
    assert "M0 ; pause for tool change" in marlin_lines
    assert "G21 ; metric" in marlin_lines
    assert "S1200 ; set spindle speed" in marlin_lines
    assert "S900 ; set spindle speed" in marlin_lines
    assert "M3 ; start spindle" in marlin_lines
    assert "M5 ; stop spindle" in marlin_lines
    assert "G4 S1.5 ; wait for 1.5 seconds" in marlin_lines
    assert marlin_lines[-1] == "M5 ; end program"
    assert any("F300" in line and ("X" in line or "Y" in line or "Z" in line)
               for line in marlin_lines)
    assert any("F250" in line and ("X" in line or "Y" in line or "Z" in line)
               for line in marlin_lines)
    assert not any(line.strip().startswith("F") for line in marlin_lines)
    assert "(" not in marlin_text
    assert "M6" not in marlin_text
    assert marlin_text.index("F300") < marlin_text.index("F250")


def test_program_export_errors_and_single_toolpath():
    doc = _multi_tool_doc()
    doc["programs"]["empty"] = {"items": [], "comment": ""}
    doc["exports"]["empty"] = {
        "source": {"type": "program", "items": ["empty"]},
        "format": {"type": "gcode", "dialect": "grbl"}}
    doc["exports"]["missing"] = {
        "source": {"type": "program", "items": ["nope"]},
        "format": {"type": "gcode", "dialect": "grbl"}}
    doc["exports"]["model_with_program"] = {
        "source": {"type": "program", "items": ["prog1"]},
        "format": {"type": "model", "filetype": "stl"}}
    doc["exports"]["single"] = {
        "source": {"type": "toolpath", "items": ["tp2"]},
        "format": {"type": "gcode", "dialect": "grbl"}}
    ctx = _context(doc)
    with pytest.raises(InvalidDataError, match="has no toolpaths"):
        run_export(ctx, "empty")
    with pytest.raises(InvalidDataError, match="Unknown program"):
        run_export(ctx, "missing")
    with pytest.raises(InvalidDataError):
        run_export(ctx, "model_with_program")
    single = run_export(ctx, "single")
    assert single.filename == "single.nc"
    text = single.content.decode()
    assert "(tool change: T1)" not in text
    assert "(tool change: T2)" in text


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    return TestClient(create_app(data_dir=tmp_path / "data"))


def test_export_download_extensions_by_dialect(client):
    response = client.post("/api/projects", json={"name": "dialects",
                                                  "doc": _multi_tool_doc()})
    assert response.status_code == 201, response.text
    project_id = response.json()["id"]
    for name, expected_filename in (("linux", "linux.ngc"), ("grbl", "grbl.nc"),
                                    ("marlin", "marlin.gcode")):
        job_response = client.post(
            "/api/projects/{}/exports/{}/run".format(project_id, name))
        assert job_response.status_code == 200, job_response.text
        job = job_response.json()
        assert job["status"] == "completed", job
        assert job["result"]["filename"] == expected_filename
        download = client.get(
            "/api/projects/{}/exports/{}/download".format(project_id, name))
        assert download.status_code == 200
        assert download.headers["content-type"].startswith("text/plain")
        assert expected_filename in download.headers.get("content-disposition", "")
        assert "G21" in download.text
        assert "M2" in download.text or name == "marlin"
