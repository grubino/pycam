"""Kinematics-based toolpath timeline and machine-time comparison.

The timeline replays the serialized basic moves of a stored toolpath and
computes a time-ordered list of segments (cutting, rapid, dwell and tool
change) using machine parameters (rapid feed, acceleration, tool change time).

Timing model:

* cutting moves (``MOVE_STRAIGHT``/``MOVE_ARC``) use the active feedrate
  (mm/min -> mm/s); arcs are treated as straight moves
* rapid moves (``MOVE_STRAIGHT_RAPID``) use the machine's ``rapid_feed``
* safety markers (``MOVE_SAFETY``) reposition the tool like the G-code export
  ``SafetyHeight`` filter / viewer backplot: the next move point becomes a
  rapid hop (retract to safety height, travel horizontally, plunge rapidly).
  The safety height is taken from the request or derived from the toolpath
  bounds (``max_z + max(2, 0.25 * z_span)``), matching the viewer's hops.
  The first move point is treated as initial positioning (machine origin is
  unknown, so no travel time is counted for it).
* ``select_tool`` machine settings add ``tool_change_time``; ``delay``
  settings add a dwell of the given seconds
* with ``acceleration`` None each motion segment is timed at constant speed;
  with an acceleration value a look-ahead trapezoidal planner is used.  Corner
  junction speeds are limited by ``min(v_prev, v_next) * max(0, cos(angle))``
  (collinear moves keep full speed, 90 degree corners stop) - a conservative
  approximation without a junction-deviation parameter.
"""

from __future__ import annotations

import math

from cam.errors import InvalidDataError
from cam.engine.toolpath import (MACHINE_SETTING, MOVE_ARC, MOVE_SAFETY,
                                 MOVE_STRAIGHT, MOVE_STRAIGHT_RAPID)

DEFAULT_RAPID_FEED = 5000.0
DEFAULT_FEEDRATE = 300.0
SAFETY_HEIGHT_MARGIN = 2.0
SAFETY_HEIGHT_SPAN_FACTOR = 0.25
EPSILON = 1e-7

TIMELINE_SUMMARY_FIELDS = (
    "total_seconds", "cutting_seconds", "rapid_seconds", "dwell_seconds",
    "tool_change_seconds", "tool_changes", "distance", "move_count")


def _same_point(a, b):
    return (abs(a[0] - b[0]) < EPSILON) and (abs(a[1] - b[1]) < EPSILON) \
        and (abs(a[2] - b[2]) < EPSILON)


def _collect_z_bounds(moves):
    """Return ``(min_z, max_z)`` over all move positions, or None."""
    min_z = None
    max_z = None
    for step in moves:
        if step.get("action") not in (MOVE_STRAIGHT, MOVE_STRAIGHT_RAPID, MOVE_ARC):
            continue
        position = step.get("position")
        if not position or len(position) < 3:
            continue
        z = float(position[2])
        if min_z is None or z < min_z:
            min_z = z
        if max_z is None or z > max_z:
            max_z = z
    if min_z is None:
        return None
    return min_z, max_z


def _derive_safety_height(min_z, max_z):
    """Derive a safety height from toolpath z bounds (same as the viewer)."""
    return max_z + max(SAFETY_HEIGHT_MARGIN,
                       (max_z - min_z) * SAFETY_HEIGHT_SPAN_FACTOR)


def _collect_entries(moves, default_feedrate, rapid_speed, tool_change_time, safe_z):
    """Replay serialized moves into chronological motion and event entries."""
    entries = []
    current = None
    pending_safety = False
    feedrate = default_feedrate
    tool_id = None

    def add_motion(kind, start, end, speed, feedrate_value):
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        dz = end[2] - start[2]
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if length <= 1e-12:
            return
        entries.append({
            "type": "motion",
            "kind": kind,
            "start": start,
            "end": end,
            "length": length,
            "speed": max(speed, 1e-9),
            "feedrate": feedrate_value,
            "direction": (dx / length, dy / length, dz / length),
            "tool_id": tool_id,
        })

    for step in moves:
        action = step.get("action")
        if action == MACHINE_SETTING:
            key = step.get("key")
            value = step.get("value")
            if key == "feedrate" and value is not None:
                try:
                    feedrate = float(value)
                except (TypeError, ValueError):
                    pass
            elif key == "select_tool":
                try:
                    tool_id = int(value)
                except (TypeError, ValueError):
                    tool_id = None
                entries.append({
                    "type": "event",
                    "kind": "tool_change",
                    "duration": max(0.0, float(tool_change_time)),
                    "tool_id": tool_id,
                    "position": current,
                })
            elif key == "delay" and value is not None:
                try:
                    delay = float(value)
                except (TypeError, ValueError):
                    delay = 0.0
                if delay > 0:
                    entries.append({
                        "type": "event",
                        "kind": "dwell",
                        "duration": delay,
                        "tool_id": tool_id,
                        "position": current,
                    })
            continue
        if action == MOVE_SAFETY:
            pending_safety = True
            continue
        if action not in (MOVE_STRAIGHT, MOVE_STRAIGHT_RAPID, MOVE_ARC):
            continue
        position = step.get("position")
        if not position or len(position) < 3:
            continue
        point = (float(position[0]), float(position[1]), float(position[2]))
        if current is None:
            # initial positioning move (travel from machine origin not counted)
            current = point
            pending_safety = False
            continue
        if pending_safety:
            pending_safety = False
            if not _same_point(current, point):
                safe_from = (current[0], current[1], safe_z)
                safe_to = (point[0], point[1], safe_z)
                add_motion("rapid", current, safe_from, rapid_speed, None)
                add_motion("rapid", safe_from, safe_to, rapid_speed, None)
                add_motion("rapid", safe_to, point, rapid_speed, None)
            current = point
            continue
        if action == MOVE_STRAIGHT_RAPID:
            add_motion("rapid", current, point, rapid_speed, None)
            current = point
            continue
        speed = feedrate / 60.0
        add_motion("cut", current, point, speed, feedrate)
        current = point
    return entries


def _plan_motion_block(block, acceleration):
    """Return per-segment durations for a contiguous run of motion entries."""
    if not block:
        return []
    if acceleration is None:
        return [entry["length"] / entry["speed"] for entry in block]
    count = len(block)
    speeds = [entry["speed"] for entry in block]
    lengths = [entry["length"] for entry in block]
    junction = [0.0] * (count + 1)
    for index in range(1, count):
        previous = block[index - 1]["direction"]
        following = block[index]["direction"]
        cosine = (previous[0] * following[0] + previous[1] * following[1]
                  + previous[2] * following[2])
        factor = max(0.0, min(1.0, cosine))
        junction[index] = min(speeds[index - 1], speeds[index]) * factor
    for index in range(count):
        reachable = math.sqrt(junction[index] * junction[index]
                              + 2.0 * acceleration * lengths[index])
        if reachable < junction[index + 1]:
            junction[index + 1] = reachable
    for index in range(count - 1, -1, -1):
        reachable = math.sqrt(junction[index + 1] * junction[index + 1]
                              + 2.0 * acceleration * lengths[index])
        if reachable < junction[index]:
            junction[index] = reachable
    durations = []
    for index in range(count):
        length = lengths[index]
        v_max = speeds[index]
        if length <= 0:
            durations.append(0.0)
            continue
        v_start = min(junction[index], v_max)
        v_end = min(junction[index + 1], v_max)
        ramp_distance = 0.0
        if v_max > v_start:
            ramp_distance += (v_max * v_max - v_start * v_start) / (2.0 * acceleration)
        if v_max > v_end:
            ramp_distance += (v_max * v_max - v_end * v_end) / (2.0 * acceleration)
        if ramp_distance <= length:
            duration = ((v_max - v_start) / acceleration
                        + (v_max - v_end) / acceleration
                        + (length - ramp_distance) / v_max)
        else:
            peak_squared = (2.0 * acceleration * length + v_start * v_start
                            + v_end * v_end) / 2.0
            peak = min(v_max, math.sqrt(max(0.0, peak_squared)))
            duration = max(0.0, (peak - v_start) / acceleration) \
                + max(0.0, (peak - v_end) / acceleration)
        durations.append(duration)
    return durations


def _assign_durations(entries, acceleration):
    """Assign a duration (seconds) to every motion and event entry."""
    durations = [0.0] * len(entries)
    index = 0
    while index < len(entries):
        entry = entries[index]
        if entry["type"] == "event":
            durations[index] = float(entry["duration"])
            index += 1
            continue
        start = index
        while index < len(entries) and entries[index]["type"] == "motion":
            index += 1
        block = entries[start:index]
        block_durations = _plan_motion_block(block, acceleration)
        for offset, duration in enumerate(block_durations):
            durations[start + offset] = duration
    return durations


def tool_info(tool, tool_name):
    """Return the serialized tool description used by timeline playback."""
    if tool is None:
        return None
    shape = getattr(tool, "shape", None)
    shape_value = shape.value if hasattr(shape, "value") else shape
    toroid_radius = getattr(tool, "toroid_radius", None)
    return {
        "name": tool_name,
        "shape": shape_value,
        "radius": float(tool.radius),
        "diameter": float(tool.diameter),
        "toroid_radius": None if toroid_radius is None else float(toroid_radius),
        "height": float(tool.height),
        "tool_id": int(tool.tool_id),
    }


def build_timeline(toolpath_name, payload, tool=None, tool_name=None, machine=None,
                   machine_name=None, safety_height=None, tool_infos=None):
    """Build a kinematics timeline from a serialized toolpath payload."""
    moves = payload.get("moves", [])
    z_bounds = _collect_z_bounds(moves)
    if z_bounds is None:
        raise InvalidDataError("Toolpath '{}' contains no moves".format(toolpath_name))
    min_z, max_z = z_bounds
    if safety_height is None:
        safe_z = _derive_safety_height(min_z, max_z)
        safety_source = "derived"
    else:
        safe_z = float(safety_height)
        if safe_z < max_z - 1e-9:
            raise InvalidDataError(
                "safety_height must be at least the highest toolpath move "
                "({:.4f})".format(max_z))
        safety_source = "request"
    rapid_feed = float(machine.rapid_feed) if machine is not None else DEFAULT_RAPID_FEED
    acceleration = None
    if machine is not None and machine.acceleration is not None:
        acceleration = float(machine.acceleration)
    tool_change_time = float(machine.tool_change_time) if machine is not None else 0.0
    default_feedrate = float(tool.feed) if tool is not None else DEFAULT_FEEDRATE
    entries = _collect_entries(moves, default_feedrate, rapid_feed / 60.0,
                               tool_change_time, safe_z)
    durations = _assign_durations(entries, acceleration)
    first_position = next((entry["start"] for entry in entries
                           if entry["type"] == "motion"), None)
    last_position = first_position
    segments = []
    clock = 0.0
    cutting_seconds = 0.0
    rapid_seconds = 0.0
    dwell_seconds = 0.0
    tool_change_seconds = 0.0
    distance = 0.0
    move_count = 0
    tool_changes = 0
    for entry, duration in zip(entries, durations):
        if entry["type"] == "event":
            if entry["kind"] == "tool_change":
                tool_changes += 1
                tool_change_seconds += duration
            else:
                dwell_seconds += duration
            if duration <= 0:
                continue
            position = (entry.get("position") or last_position or first_position
                        or (0.0, 0.0, 0.0))
            from_point = [round(float(value), 6) for value in position]
            to_point = list(from_point)
            kind = entry["kind"]
            feedrate_value = None
            tool_id = entry.get("tool_id")
            last_position = position
        else:
            kind = entry["kind"]
            from_point = [round(float(value), 6) for value in entry["start"]]
            to_point = [round(float(value), 6) for value in entry["end"]]
            feedrate_value = entry["feedrate"]
            tool_id = entry.get("tool_id")
            distance += entry["length"]
            move_count += 1
            if kind == "cut":
                cutting_seconds += duration
            else:
                rapid_seconds += duration
            last_position = entry["end"]
        start_time = clock
        clock += duration
        segments.append({
            "kind": kind,
            "start": round(start_time, 6),
            "end": round(clock, 6),
            "duration": round(duration, 6),
            "feedrate": (None if feedrate_value is None
                         else round(float(feedrate_value), 3)),
            "tool_id": tool_id,
            "from": from_point,
            "to": to_point,
        })
    total_seconds = (cutting_seconds + rapid_seconds + dwell_seconds
                     + tool_change_seconds)
    if tool_infos is None:
        tool_infos = {}
        primary_info = tool_info(tool, tool_name)
        if primary_info is not None:
            tool_infos[str(primary_info["tool_id"])] = primary_info
    else:
        tool_infos = dict(tool_infos)
    return {
        "toolpath": toolpath_name,
        "machine": machine_name,
        "machine_params": {
            "rapid_feed": rapid_feed,
            "acceleration": acceleration,
            "tool_change_time": tool_change_time,
        },
        "tool": tool_info(tool, tool_name),
        "tools": tool_infos,
        "safety_height": round(safe_z, 4),
        "safety_height_source": safety_source,
        "total_seconds": round(total_seconds, 6),
        "cutting_seconds": round(cutting_seconds, 6),
        "rapid_seconds": round(rapid_seconds, 6),
        "dwell_seconds": round(dwell_seconds, 6),
        "tool_change_seconds": round(tool_change_seconds, 6),
        "tool_changes": tool_changes,
        "distance": round(distance, 4),
        "move_count": move_count,
        "segments": segments,
    }


def summarize_timeline(result):
    """Return the compact summary fields of a timeline result."""
    return {field: result[field] for field in TIMELINE_SUMMARY_FIELDS}
