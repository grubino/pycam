"""G-code import parser and backplot builder.

Parses 3-axis G-code programs (``G0``/``G1``/``G2``/``G3``) into a backplot
payload that reuses the viewer and timeline infrastructure:

* ``moves``: serialized toolpath steps (move actions, feedrate/tool/dwell
  machine settings) compatible with the 3D viewer and kinematics timeline;
* ``stats`` / ``summary``: bounds, distances, move/arc/tool/feed counts and
  parser warnings;
* ``timeline``: kinematics timeline built from the parsed moves.

Supported G-code features: modal motion, absolute/incremental positioning
(``G90``/``G91``), metric/imperial units (``G20``/``G21``), XY-plane arcs
(``G2``/``G3`` with ``I``/``J`` offsets or ``R`` radius), feedrates (``F``),
dwells (``G4``), tool selection/change (``T``/``M6``, ``M0`` pauses and
``(tool change: Tn)`` comments), comments (``;`` and ``(...)``), line
numbers (``N``) and checksums. Unsupported commands are skipped and
reported in the summary warnings.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from cam.engine.toolpath import (MACHINE_SETTING, MOVE_STRAIGHT,
                                 MOVE_STRAIGHT_RAPID, MOVES_LIST)
from cam.errors import InvalidDataError
from cam.timeline import build_timeline

GCODE_EXTENSIONS = (".nc", ".ngc", ".gcode", ".gco", ".tap", ".cnc")

ARC_TOLERANCE_MM = 0.05
MAX_ARC_SEGMENTS = 720

_WORD_PATTERN = re.compile(
    r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
_PAREN_COMMENT = re.compile(r"\(([^()]*)\)")
_TOOL_CHANGE_COMMENT = re.compile(r"tool\s*change\s*:\s*T(\d+)", re.IGNORECASE)

# G codes that are harmless modal setup commands for a backplot.
_IGNORED_G_CODES = frozenset(
    (40, 49, 54, 55, 56, 57, 58, 59, 61, 64, 94))
_IGNORED_M_CODES = frozenset(
    (3, 4, 5, 7, 8, 9, 10, 11, 48, 50, 51, 52, 53))


def _strip_comments(line):
    """Split a G-code line into code (without comments) and comments."""
    comments = []
    work = line
    while True:
        match = _PAREN_COMMENT.search(work)
        if match is None:
            break
        comments.append(match.group(1))
        work = work[:match.start()] + " " + work[match.end():]
    if ";" in work:
        work, comment = work.split(";", 1)
        comments.append(comment)
    return work, comments


def _code_label(letter, value):
    number = float(value)
    if number.is_integer():
        return "{}{}".format(letter, int(number))
    return "{}{:g}".format(letter, number)


def _same_point(a, b):
    return (abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9
            and abs(a[2] - b[2]) < 1e-9)


def _distance(a, b):
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    dz = b[2] - a[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _arc_center_from_radius(start_x, start_y, end_x, end_y, radius, ccw):
    """Return the XY center of an arc defined by an ``R`` radius word."""
    if abs(radius) <= 1e-9:
        return None
    dx = end_x - start_x
    dy = end_y - start_y
    chord = math.hypot(dx, dy)
    if chord <= 1e-9:
        return None
    r = abs(radius)
    half = chord / 2.0
    if r < half:
        r = half
    height = math.sqrt(max(0.0, r * r - half * half))
    mid_x = (start_x + end_x) / 2.0
    mid_y = (start_y + end_y) / 2.0
    # Unit vector perpendicular to the chord pointing to its left.
    nx = -dy / chord
    ny = dx / chord
    sign = 1.0 if ccw else -1.0
    if radius < 0:
        sign = -sign
    return (mid_x + sign * height * nx, mid_y + sign * height * ny)


def _flatten_arc(start, end, center, ccw):
    """Flatten a G2/G3 arc into a list of target points (chord endpoints)."""
    x0, y0, z0 = start
    x1, y1, z1 = end
    center_x, center_y = center
    radius = math.hypot(x0 - center_x, y0 - center_y)
    if radius <= 1e-9:
        return []
    start_angle = math.atan2(y0 - center_y, x0 - center_x)
    end_angle = math.atan2(y1 - center_y, x1 - center_x)
    same_end = math.hypot(x1 - x0, y1 - y0) <= 1e-6
    two_pi = 2.0 * math.pi
    if ccw:
        delta = (end_angle - start_angle) % two_pi
        if delta <= 1e-9:
            delta = two_pi if same_end else 0.0
    else:
        delta = -((start_angle - end_angle) % two_pi)
        if abs(delta) <= 1e-9:
            delta = -two_pi if same_end else 0.0
    if abs(delta) <= 1e-9:
        return []
    if radius > ARC_TOLERANCE_MM:
        cosine = max(-1.0, min(1.0, 1.0 - ARC_TOLERANCE_MM / radius))
        max_step = 2.0 * math.acos(cosine)
    else:
        max_step = math.pi / 2.0
    max_step = max(max_step, 0.01)
    steps = min(MAX_ARC_SEGMENTS,
                max(1, int(math.ceil(abs(delta) / max_step))))
    points = []
    for index in range(1, steps + 1):
        fraction = index / steps
        angle = start_angle + delta * fraction
        if index == steps:
            px, py = x1, y1
        else:
            px = center_x + radius * math.cos(angle)
            py = center_y + radius * math.sin(angle)
        pz = z0 + (z1 - z0) * fraction
        points.append((px, py, pz))
    return points


def parse_gcode(text, name="program"):
    """Parse G-code text into a backplot payload.

    Returns a dict with ``moves`` (serialized toolpath steps), ``stats``
    (viewer/timeline-compatible statistics), ``summary`` (G-code counters,
    tools, feedrates and warnings) and ``timeline`` (kinematics timeline).
    """
    lines = text.lstrip("\ufeff").splitlines()
    moves = [{"action": int(MOVE_STRAIGHT_RAPID), "position": [0.0, 0.0, 0.0]}]
    warnings = {}
    motion_emitted = 0

    def warn(message):
        warnings[message] = warnings.get(message, 0) + 1

    def emit_setting(key, value):
        moves.append({"action": int(MACHINE_SETTING), "key": key, "value": value})

    def emit_motion(action, target):
        nonlocal motion_emitted
        point = [round(float(coord), 6) for coord in target]
        moves.append({"action": int(action), "position": point})
        motion_emitted += 1
        return point

    x = y = z = 0.0
    motion = 0
    absolute = True
    unit_scale = 1.0
    plane = 17
    feedrate = None
    current_tool = None
    pending_tool = None
    source_units = set()
    feed_values = set()
    tools = []
    tool_change_count = 0
    command_count = 0
    skipped_lines = 0
    raw_move_count = 0
    rapid_move_count = 0
    cut_move_count = 0
    arc_count = 0
    arc_segments = 0
    dwell_count = 0
    distance_cut = 0.0
    distance_rapid = 0.0

    def commit_tool_change(tool_id):
        nonlocal current_tool, pending_tool, tool_change_count
        if tool_id is None:
            return
        tool_id = int(tool_id)
        pending_tool = None
        if tool_id == current_tool:
            return
        current_tool = tool_id
        tool_change_count += 1
        if tool_id not in tools:
            tools.append(tool_id)
        emit_setting("select_tool", tool_id)

    for raw_line in lines:
        work, comments = _strip_comments(raw_line)
        for comment in comments:
            tool_match = _TOOL_CHANGE_COMMENT.search(comment)
            if tool_match:
                pending_tool = int(tool_match.group(1))
        work = work.strip()
        if not work or work.startswith("%"):
            continue
        if "*" in work:
            work = work.split("*", 1)[0]
        words = _WORD_PATTERN.findall(work)
        if not words:
            skipped_lines += 1
            continue
        command_count += 1

        g_codes = []
        m_codes = []
        axis_words = {}
        arc_words = {}
        feed_word = None
        p_word = None
        s_word = None
        for letter, number in words:
            letter = letter.upper()
            value = float(number)
            if letter == "G":
                g_codes.append(value)
            elif letter == "M":
                m_codes.append(value)
            elif letter == "T":
                pending_tool = int(round(value))
            elif letter in ("X", "Y", "Z"):
                axis_words[letter] = value
            elif letter in ("I", "J", "K", "R"):
                arc_words[letter] = value
            elif letter == "F":
                feed_word = value
            elif letter == "P":
                p_word = value
            elif letter == "S":
                s_word = value
            elif letter in ("N", "O"):
                continue
            elif letter in ("A", "B", "C", "U", "V", "W", "L", "H", "D", "E",
                            "Q"):
                warn("Unsupported word {} ignored".format(letter))

        dwell_requested = False
        motion_specified = False
        suppress_motion = False
        for raw_code in g_codes:
            code = int(raw_code) if float(raw_code).is_integer() else float(raw_code)
            if code in (0, 1, 2, 3):
                motion = int(code)
                motion_specified = True
            elif code == 4:
                dwell_requested = True
            elif code in (17, 18, 19):
                plane = int(code)
            elif code == 20:
                unit_scale = 25.4
                source_units.add("inch")
            elif code == 21:
                unit_scale = 1.0
                source_units.add("mm")
            elif code == 80:
                motion = None
            elif code == 90:
                absolute = True
            elif code == 91:
                absolute = False
            elif code in _IGNORED_G_CODES:
                continue
            elif code == 92:
                warn("G92 coordinate offsets ignored")
                suppress_motion = True
            elif code in (28, 30):
                warn("{} homing ignored".format(_code_label("G", code)))
                suppress_motion = True
            elif code in (41, 42, 43):
                warn("{} cutter compensation ignored".format(_code_label("G", code)))
                suppress_motion = True
            elif code in (93, 95):
                warn("{} feed mode ignored".format(_code_label("G", code)))
                suppress_motion = True
            else:
                warn("{} ignored".format(_code_label("G", code)))
                suppress_motion = True

        if feed_word is not None:
            new_feedrate = feed_word * unit_scale
            if new_feedrate > 0 and (feedrate is None
                                     or abs(new_feedrate - feedrate) > 1e-9):
                feedrate = new_feedrate
                feed_values.add(round(new_feedrate, 3))
                emit_setting("feedrate", round(new_feedrate, 3))

        program_end = False
        for raw_code in m_codes:
            code = int(raw_code) if float(raw_code).is_integer() else float(raw_code)
            if code == 6:
                commit_tool_change(pending_tool if pending_tool is not None
                                   else current_tool)
            elif code in (0, 1):
                if pending_tool is not None:
                    commit_tool_change(pending_tool)
            elif code in (2, 30):
                program_end = True
            elif code in _IGNORED_M_CODES:
                continue
            else:
                warn("{} ignored".format(_code_label("M", code)))

        if dwell_requested:
            seconds = p_word if p_word is not None else s_word
            if seconds is not None and seconds > 0:
                dwell_count += 1
                emit_setting("delay", round(float(seconds), 6))

        has_axis = bool(axis_words)
        skip_modal_motion = suppress_motion and not motion_specified
        if (has_axis or (motion in (2, 3) and bool(arc_words))) and not skip_modal_motion:
            tx, ty, tz = x, y, z
            if "X" in axis_words:
                value = axis_words["X"] * unit_scale
                tx = value if absolute else x + value
            if "Y" in axis_words:
                value = axis_words["Y"] * unit_scale
                ty = value if absolute else y + value
            if "Z" in axis_words:
                value = axis_words["Z"] * unit_scale
                tz = value if absolute else z + value
            current_point = (x, y, z)
            target_point = (tx, ty, tz)
            if motion is None:
                warn("Coordinate words without motion mode ignored")
            elif motion == 0:
                rapid_move_count += 1
                raw_move_count += 1
                if not _same_point(current_point, target_point):
                    emit_motion(MOVE_STRAIGHT_RAPID, target_point)
                    distance_rapid += _distance(current_point, target_point)
                x, y, z = tx, ty, tz
            elif motion == 1:
                cut_move_count += 1
                raw_move_count += 1
                if not _same_point(current_point, target_point):
                    emit_motion(MOVE_STRAIGHT, target_point)
                    distance_cut += _distance(current_point, target_point)
                x, y, z = tx, ty, tz
            elif motion in (2, 3):
                arc_count += 1
                raw_move_count += 1
                ccw = motion == 3
                center = None
                if "I" in arc_words or "J" in arc_words:
                    center = (
                        x + arc_words.get("I", 0.0) * unit_scale,
                        y + arc_words.get("J", 0.0) * unit_scale,
                    )
                elif "R" in arc_words:
                    center = _arc_center_from_radius(
                        x, y, tx, ty, arc_words["R"] * unit_scale, ccw)
                    if center is None:
                        warn("Invalid arc radius")
                if plane != 17:
                    warn("Arcs in G{} plane unsupported; drawn as line".format(plane))
                    center = None
                if center is None:
                    if plane == 17:
                        warn("Arc without center (I/J/R) drawn as line")
                    if not _same_point(current_point, target_point):
                        emit_motion(MOVE_STRAIGHT, target_point)
                        distance_cut += _distance(current_point, target_point)
                    x, y, z = tx, ty, tz
                else:
                    radius_start = math.hypot(x - center[0], y - center[1])
                    radius_end = math.hypot(tx - center[0], ty - center[1])
                    if radius_start <= 1e-9:
                        warn("Zero-radius arc drawn as line")
                        if not _same_point(current_point, target_point):
                            emit_motion(MOVE_STRAIGHT, target_point)
                            distance_cut += _distance(current_point, target_point)
                    else:
                        if abs(radius_start - radius_end) > max(
                                0.05, 0.02 * radius_start):
                            warn("Arc radius mismatch")
                        points = _flatten_arc(current_point, target_point,
                                              center, ccw)
                        if not points:
                            warn("Empty arc drawn as line")
                            if not _same_point(current_point, target_point):
                                emit_motion(MOVE_STRAIGHT, target_point)
                                distance_cut += _distance(current_point,
                                                          target_point)
                        else:
                            previous = current_point
                            for point in points:
                                emit_motion(MOVE_STRAIGHT, point)
                                distance_cut += _distance(previous, point)
                                previous = point
                            arc_segments += len(points)
                    x, y, z = tx, ty, tz
        if program_end:
            break

    if motion_emitted == 0:
        raise InvalidDataError("G-code contains no motion commands")
    positions = [
        step["position"]
        for step in moves
        if step.get("action") in MOVES_LIST and step.get("position")
    ]
    xs = [point[0] for point in positions]
    ys = [point[1] for point in positions]
    zs = [point[2] for point in positions]
    bounds = {
        "min": [round(min(xs), 6), round(min(ys), 6), round(min(zs), 6)],
        "max": [round(max(xs), 6), round(max(ys), 6), round(max(zs), 6)],
    }
    timeline = build_timeline(name, {"moves": moves, "stats": {}})
    stats = {
        "step_count": len(moves),
        "move_count": raw_move_count,
        "distance": round(distance_cut + distance_rapid, 4),
        "duration_minutes": round(float(timeline["total_seconds"]) / 60.0, 6),
        "bounds": bounds,
    }
    if not source_units:
        source_unit_label = "mm"
    elif len(source_units) == 1:
        source_unit_label = next(iter(source_units))
    else:
        source_unit_label = "mixed"
    warning_list = [
        "{} (x{})".format(message, count) if count > 1 else message
        for message, count in sorted(warnings.items())
    ]
    summary = {
        "line_count": len(lines),
        "command_count": command_count,
        "move_count": raw_move_count,
        "rapid_moves": rapid_move_count,
        "cut_moves": cut_move_count,
        "arc_count": arc_count,
        "arc_segments": arc_segments,
        "dwell_count": dwell_count,
        "tool_changes": tool_change_count,
        "tool_count": len(tools),
        "tools": sorted(tools),
        "feedrates": sorted(feed_values),
        "units": "mm",
        "source_units": source_unit_label,
        "cut_distance": round(distance_cut, 4),
        "rapid_distance": round(distance_rapid, 4),
        "skipped_lines": skipped_lines,
        "warnings": warning_list,
    }
    return {"moves": moves, "stats": stats, "summary": summary, "timeline": timeline}


def parse_gcode_file(path, name=None):
    """Parse a G-code file from disk into a backplot payload."""
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8-sig", errors="replace")
    return parse_gcode(text, name=name or file_path.name)


def summarize_backplot(parsed):
    """Return the compact asset metadata stored for a G-code upload."""
    summary = dict(parsed["summary"])
    return {
        "kind": "gcode",
        "bounds": parsed["stats"]["bounds"],
        "distance": parsed["stats"]["distance"],
        "duration_minutes": parsed["stats"]["duration_minutes"],
        **summary,
    }


def build_asset_backplot(asset):
    """Build the backplot API payload for a stored G-code asset."""
    parsed = parse_gcode_file(asset["path"], name=asset["filename"])
    return {"asset_id": asset["id"], "filename": asset["filename"], **parsed}

