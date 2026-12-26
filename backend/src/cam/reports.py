"""Verification reports for simulated toolpaths (JSON and printable HTML).

A verification report bundles everything needed to review a simulated job:
project/toolpath identity, tool/process/machine/material setup, heightmap
simulation statistics, gouge/leftover verification, machine work-envelope
fit and the kinematics timing estimate.  Reports are built from a fresh
simulation run (the heightmap itself is omitted from the report payload).
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone

from cam import __version__
from cam.executor import resolve_toolpath_source
from cam.simulation import simulate_toolpath
from cam.timeline import build_timeline, summarize_timeline, tool_info

REPORT_TYPE = "verification"
REPORT_VERSION = 1


def _violation_text(violations):
    return ", ".join(
        "{} {} +{} mm".format(item["axis"], item["side"], item["excess"])
        for item in violations)


def build_verification_report(ctx, project_record, toolpath_name, toolpath_payload,
                              stock_name, resolution=None, tolerance=None, models=None,
                              machine_name=None, progress=None, simulation=None):
    """Simulate a toolpath and assemble a structured verification report dict.

    ``simulation`` may be passed when a previously computed/persisted
    simulation result should be reused instead of recomputing the heightmap.
    """
    if simulation is None:
        simulation = simulate_toolpath(
            ctx, toolpath_name, toolpath_payload, stock_name,
            resolution=resolution, tolerance=tolerance, models=models,
            machine_name=machine_name, progress=progress)
    task, tool = resolve_toolpath_source(ctx, toolpath_name)
    stock = ctx.project.stock[stock_name]
    process = ctx.project.processes.get(task.process)
    resolved_machine_name = machine_name if machine_name is not None else task.machine
    machine = ctx.project.machines.get(resolved_machine_name) if resolved_machine_name else None
    material = ctx.project.materials.get(stock.material) if stock.material else None
    verification = simulation["verification"]
    machine_check = verification.get("machine")

    warnings = []
    if verification["gouge_samples"]:
        warnings.append(
            "Gouge exceeds tolerance: {} sample(s), maximum {:.3f} mm".format(
                verification["gouge_samples"], verification["max_gouge"]))
    if verification["leftover_samples"]:
        warnings.append(
            "Leftover material exceeds tolerance: {} sample(s), maximum {:.3f} mm".format(
                verification["leftover_samples"], verification["max_leftover"]))
    if verification["skipped_models"]:
        warnings.append(
            "2D models skipped during heightmap verification: {}".format(
                ", ".join(verification["skipped_models"])))
    if verification["outside_stock_samples"]:
        warnings.append(
            "{} model sample(s) fall outside the stock".format(
                verification["outside_stock_samples"]))
    if machine_check is not None and not machine_check["fits"]:
        warnings.append(
            "Machine '{}' work envelope exceeded: {}".format(
                machine_check["machine"], _violation_text(machine_check["violations"])))

    machine_fits = None if machine_check is None else bool(machine_check["fits"])
    overall_passed = bool(verification["passed"]) and machine_fits is not False
    timeline_result = build_timeline(
        toolpath_name, toolpath_payload, tool=tool, tool_name=task.tool,
        machine=machine, machine_name=resolved_machine_name)
    timeline = {
        "machine": resolved_machine_name,
        "machine_params": timeline_result["machine_params"],
        "safety_height": timeline_result["safety_height"],
        **summarize_timeline(timeline_result),
    }
    tool_data = tool_info(tool, task.tool) or {}
    tool_data = {
        **tool_data,
        "feed": float(tool.feed),
        "flutes": int(tool.flutes),
        "spindle": tool.spindle.model_dump(mode="json"),
    }
    process_data = {"name": task.process}
    if process is not None:
        process_data.update(process.model_dump(mode="json"))
    machine_data = None
    if machine is not None:
        machine_data = {"name": resolved_machine_name, **machine.model_dump(mode="json")}
    material_data = None
    if material is not None:
        material_data = {"name": stock.material, **material.model_dump(mode="json")}
    return {
        "report_type": REPORT_TYPE,
        "report_version": REPORT_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "application": {"name": "PyCAM Web", "version": __version__},
        "project": {
            "id": project_record["id"],
            "name": project_record["name"],
            "revision": project_record.get("revision"),
        },
        "toolpath": {"name": toolpath_name, "stats": toolpath_payload.get("stats", {})},
        "setup": {
            "tool": tool_data,
            "process": process_data,
            "machine": machine_data,
            "material": material_data,
        },
        "stock": {
            "name": stock_name,
            "material": stock.material,
            "bounds": simulation["bounds"],
        },
        "simulation": {
            "parameters": {
                "resolution": resolution,
                "tolerance": verification["tolerance"],
                "models": list(verification["models"]),
                "skipped_models": list(verification["skipped_models"]),
            },
            "grid": simulation["grid"],
            "stats": simulation["stats"],
            "verification": verification,
        },
        "timeline": timeline,
        "summary": {
            "passed": overall_passed,
            "verification_passed": bool(verification["passed"]),
            "machine_fits": machine_fits,
            "warnings": warnings,
        },
    }


def render_verification_report_json(report):
    """Serialize a verification report dict as pretty-printed JSON."""
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def _safe_report_part(value, fallback):
    import re
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("_.")
    return cleaned or fallback


def verification_report_filename(project_name, toolpath_name, output_format):
    extension = "json" if output_format == "json" else "html"
    return "{}_{}_verification.{}".format(
        _safe_report_part(project_name, "project"),
        _safe_report_part(toolpath_name, "toolpath"),
        extension)


def render_verification_report(report, output_format):
    """Return ``(content, media_type, extension)`` for ``html`` or ``json``."""
    if output_format == "json":
        return render_verification_report_json(report), "application/json", "json"
    return render_verification_report_html(report), "text/html; charset=utf-8", "html"


_REPORT_CSS = """
* { box-sizing: border-box; }
body { margin: 0; padding: 32px 16px; background: #f1f4f8; color: #1c2430;
  font: 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
main { max-width: 920px; margin: 0 auto; padding: 36px 40px; background: #ffffff;
  border: 1px solid #d9e1eb; border-radius: 14px; }
header { border-bottom: 2px solid #1f3a5f; padding-bottom: 18px; margin-bottom: 24px; }
h1 { margin: 0 0 6px; font-size: 26px; color: #12283f; letter-spacing: -0.02em; }
h2 { margin: 28px 0 10px; font-size: 16px; color: #12283f; }
.subtitle { margin: 0; color: #5a6a7d; }
.meta { margin-top: 10px; font-size: 12px; color: #6a7889; }
.verdicts { display: flex; flex-wrap: wrap; gap: 12px; margin: 20px 0 8px; }
.verdict { display: flex; align-items: center; gap: 8px; padding: 10px 14px;
  border: 1px solid #d9e1eb; border-radius: 10px; background: #f8fafc; }
.verdict-label { color: #5a6a7d; font-size: 12px; text-transform: uppercase;
  letter-spacing: 0.04em; }
.badge { display: inline-block; padding: 2px 9px; border-radius: 999px;
  font-size: 12px; font-weight: 600; }
.badge.ok { background: #dcfce7; color: #166534; }
.badge.bad { background: #fee2e2; color: #991b1b; }
.badge.neutral { background: #e2e8f0; color: #475569; }
table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 13px; }
th, td { padding: 7px 10px; border-bottom: 1px solid #e6ecf2; text-align: left;
  vertical-align: top; }
th { width: 34%; color: #5a6a7d; font-weight: 600; background: #f8fafc; }
td.num { font-variant-numeric: tabular-nums; }
.warnings { margin: 8px 0 0; padding: 10px 14px 10px 30px; border: 1px solid #f5d0a9;
  border-radius: 10px; background: #fff8ee; color: #7c4a12; }
.muted { color: #6a7889; }
footer { margin-top: 30px; padding-top: 14px; border-top: 1px solid #e6ecf2;
  font-size: 12px; color: #6a7889; }
@media print { body { padding: 0; background: #ffffff; }
  main { max-width: none; border: 0; padding: 12px 0; } }
"""


def _e(value):
    return html.escape("" if value is None else str(value))


def _fmt(value, digits=2):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return ("{:." + str(digits) + "f}").format(value)
    return _e(value)


def _badge(label, state):
    return '<span class="badge {}">{}</span>'.format(state, _e(label))


def _table(rows):
    body = "".join(
        '<tr><th scope="row">{}</th><td>{}</td></tr>'.format(_e(label), value)
        for label, value in rows)
    return "<table><tbody>{}</tbody></table>".format(body)


def _vec(values, digits=2):
    if not values:
        return "—"
    return ", ".join(_fmt(float(value), digits) for value in values)


def _render_setup(report):
    setup = report["setup"]
    tool = setup.get("tool")
    process = setup.get("process")
    machine = setup.get("machine")
    material = setup.get("material")
    stock = report["stock"]
    tool_text = "not set"
    if tool:
        tool_text = "{} — {} Ø{} mm{} · {} flute(s) · feed {} mm/min · spindle {} rpm".format(
            _e(tool.get("name")), _e(tool.get("shape")),
            _fmt(tool.get("diameter"), 2),
            " ({} mm toroid)".format(_fmt(tool.get("toroid_radius"), 2))
            if tool.get("toroid_radius") is not None else "",
            _fmt(tool.get("flutes")), _fmt(tool.get("feed"), 0),
            _fmt((tool.get("spindle") or {}).get("speed"), 0))
    process_text = "not set"
    if process and process.get("strategy"):
        process_text = "{} — step down {} mm · overlap {} · {} / {}".format(
            _e(process.get("name")), _fmt(process.get("step_down"), 3),
            _fmt(process.get("overlap"), 3), _e(process.get("strategy")),
            _e(process.get("path_pattern")))
    machine_text = "not assigned"
    if machine:
        area = machine.get("work_area") or {}
        origin = machine.get("work_origin") or {}
        machine_text = (
            "{} — work area {}×{}×{} mm · origin ({}, {}, {}) · max feed {} mm/min · "
            "rapid {} mm/min · dialect {}".format(
                _e(machine.get("name")), _fmt(area.get("x"), 0),
                _fmt(area.get("y"), 0), _fmt(area.get("z"), 0),
                _fmt(origin.get("x"), 0), _fmt(origin.get("y"), 0),
                _fmt(origin.get("z"), 0), _fmt(machine.get("max_feed"), 0),
                _fmt(machine.get("rapid_feed"), 0), _e(machine.get("dialect"))))
    material_text = "not assigned"
    if material:
        material_text = "{} — cutting speed {} m/min · chip load factor {}".format(
            _e(material.get("name")), _fmt(material.get("cutting_speed"), 1),
            _fmt(material.get("chipload_factor"), 4))
    bounds = stock.get("bounds") or {}
    rows = [
        ("Project", _e(report["project"]["name"])),
        ("Revision", _fmt(report["project"].get("revision"))),
        ("Toolpath", _e(report["toolpath"]["name"])),
        ("Tool", tool_text),
        ("Process", process_text),
        ("Machine", machine_text),
        ("Material", material_text),
        ("Stock", "{} — material {}".format(_e(stock.get("name")),
                                           _e(stock.get("material") or "none"))),
        ("Stock box (mm)", "{} → {}".format(
            _vec(bounds.get("min")), _vec(bounds.get("max")))),
    ]
    return _table(rows)


def _render_simulation(report):
    simulation = report["simulation"]
    verification = simulation["verification"]
    stats = simulation["stats"]
    grid = simulation["grid"]
    cell_size = grid.get("cell_size") or [None, None]
    requested = simulation["parameters"].get("resolution")
    return _table([
        ("Grid", "{} × {} cells · {} × {} mm per cell".format(
            _fmt(grid.get("nx")), _fmt(grid.get("ny")),
            _fmt(cell_size[0], 3),
            _fmt(cell_size[1] if len(cell_size) > 1 else None, 3))),
        ("Requested resolution", _fmt(requested, 3) if requested is not None else "auto"),
        ("Tolerance", "{} mm".format(_fmt(verification.get("tolerance"), 3))),
        ("Stock volume", "{} cm³".format(_fmt(stats.get("stock_volume", 0) / 1000, 2))),
        ("Removed volume", "{} cm³ ({}%)".format(
            _fmt(stats.get("removed_volume", 0) / 1000, 2),
            _fmt(stats.get("removed_percent"), 2))),
        ("Remaining volume", "{} cm³".format(
            _fmt(stats.get("remaining_volume", 0) / 1000, 2))),
        ("Cutting moves / samples", "{} / {}".format(
            _fmt(stats.get("cutting_moves")), _fmt(stats.get("samples")))),
        ("Surface z range", "{} .. {} mm (top {} / floor {})".format(
            _fmt(stats.get("min_z"), 3), _fmt(stats.get("max_z"), 3),
            _fmt(grid.get("top_z"), 3), _fmt(grid.get("floor_z"), 3))),
    ])


def _render_verification(report):
    verification = report["simulation"]["verification"]
    return _table([
        ("Result", _badge("PASSED", "ok") if verification.get("passed")
         else _badge("REVIEW REQUIRED", "bad")),
        ("Sample points", _fmt(verification.get("sample_count"))),
        ("Gouge (too deep)", "{} sample(s), maximum {} mm".format(
            _fmt(verification.get("gouge_samples")),
            _fmt(verification.get("max_gouge"), 3))),
        ("Leftover material", "{} sample(s), maximum {} mm".format(
            _fmt(verification.get("leftover_samples")),
            _fmt(verification.get("max_leftover"), 3))),
        ("Verified models", _e(", ".join(verification.get("models") or [])) or "none"),
        ("Skipped 2D models", _e(", ".join(verification.get("skipped_models") or []))
         or "none"),
        ("Outside stock samples", _fmt(verification.get("outside_stock_samples"))),
    ])


def _render_machine(report):
    machine_check = report["simulation"]["verification"].get("machine")
    if not machine_check:
        return ('<p class="muted">No machine assigned to the task; '
                "the work-envelope check was skipped.</p>")
    violations = machine_check.get("violations") or []
    return _table([
        ("Machine", _e(machine_check.get("machine"))),
        ("Work-envelope check", _badge("FITS", "ok") if machine_check.get("fits")
         else _badge("EXCEEDS", "bad")),
        ("Work origin (mm)", _vec(machine_check.get("work_origin"))),
        ("Work area (mm)", _vec(machine_check.get("work_area"))),
        ("Violations", _e(_violation_text(violations)) if violations else "none"),
    ])


def _render_timeline(report):
    timeline = report.get("timeline")
    if not timeline:
        return '<p class="muted">Timeline estimate unavailable.</p>'
    params = timeline.get("machine_params") or {}
    return _table([
        ("Machine", _e(timeline.get("machine") or "none")),
        ("Total time", "{} s".format(_fmt(timeline.get("total_seconds"), 2))),
        ("Cutting / rapid", "{} s / {} s".format(
            _fmt(timeline.get("cutting_seconds"), 2),
            _fmt(timeline.get("rapid_seconds"), 2))),
        ("Dwell / tool change", "{} s / {} s ({} change(s))".format(
            _fmt(timeline.get("dwell_seconds"), 2),
            _fmt(timeline.get("tool_change_seconds"), 2),
            _fmt(timeline.get("tool_changes")))),
        ("Distance / moves", "{} mm / {}".format(
            _fmt(timeline.get("distance"), 1), _fmt(timeline.get("move_count")))),
        ("Machine motion", "rapid {} mm/min · {}".format(
            _fmt(params.get("rapid_feed"), 0),
            "constant speed" if params.get("acceleration") is None
            else "acceleration {} mm/s²".format(_fmt(params.get("acceleration"), 1)))),
        ("Safety height", "{} mm".format(_fmt(timeline.get("safety_height"), 2))),
    ])


def _render_toolpath_stats(report):
    stats = report["toolpath"].get("stats") or {}
    return _table([
        ("Steps", _fmt(stats.get("step_count"))),
        ("Moves", _fmt(stats.get("move_count"))),
        ("Machine distance", "{} mm".format(_fmt(stats.get("distance"), 1))),
        ("Machine duration", "{} min".format(_fmt(stats.get("duration_minutes"), 2))),
    ])


def render_verification_report_html(report):
    """Render a verification report dict as a self-contained printable HTML page."""
    summary = report["summary"]
    project_name = _e(report["project"]["name"])
    toolpath_name = _e(report["toolpath"]["name"])
    overall_badge = _badge(
        "PASS" if summary["passed"] else "REVIEW REQUIRED",
        "ok" if summary["passed"] else "bad")
    verification_badge = _badge(
        "PASSED" if summary["verification_passed"] else "REVIEW REQUIRED",
        "ok" if summary["verification_passed"] else "bad")
    if summary["machine_fits"] is None:
        machine_badge = _badge("NOT CHECKED", "neutral")
    else:
        machine_badge = _badge(
            "FITS" if summary["machine_fits"] else "EXCEEDS",
            "ok" if summary["machine_fits"] else "bad")
    warnings_html = ""
    if summary["warnings"]:
        items = "".join("<li>{}</li>".format(_e(warning)) for warning in summary["warnings"])
        warnings_html = (
            '<section><h2>Warnings</h2><ul class="warnings">{}</ul></section>'.format(items))
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Verification Report — {}</title>".format(project_name)
        + "<style>{}</style></head><body><main>".format(_REPORT_CSS)
        + "<header><h1>Verification Report</h1>"
        + '<p class="subtitle">{} — toolpath {}</p>'.format(project_name, toolpath_name)
        + '<p class="meta">Generated {} · {} {}</p></header>'.format(
            _e(report["generated_at"]), _e(report["application"]["name"]),
            _e(report["application"]["version"]))
        + '<div class="verdicts">'
        + '<div class="verdict"><span class="verdict-label">Overall</span>{}</div>'.format(
            overall_badge)
        + '<div class="verdict"><span class="verdict-label">Surface</span>{}</div>'.format(
            verification_badge)
        + '<div class="verdict"><span class="verdict-label">Machine</span>{}</div>'.format(
            machine_badge)
        + "</div>"
        + warnings_html
        + "<section><h2>Job setup</h2>{}</section>".format(_render_setup(report))
        + "<section><h2>Simulation</h2>{}</section>".format(_render_simulation(report))
        + "<section><h2>Surface verification</h2>{}</section>".format(
            _render_verification(report))
        + "<section><h2>Machine work envelope</h2>{}</section>".format(
            _render_machine(report))
        + "<section><h2>Kinematics timeline</h2>{}</section>".format(
            _render_timeline(report))
        + "<section><h2>Toolpath statistics</h2>{}</section>".format(
            _render_toolpath_stats(report))
        + "<footer>Generated by {} {} · verification report v{}</footer>".format(
            _e(report["application"]["name"]), _e(report["application"]["version"]),
            _e(report["report_version"]))
        + "</main></body></html>\n"
    )
