"""Shared machine helpers (work-envelope verification)."""

from __future__ import annotations


def check_machine_envelope(machine_name, machine, toolpath_payload):
    """Check toolpath bounds against the machine's work envelope."""
    origin_axes = machine.work_origin
    origin = [
        0.0 if value is None else float(value)
        for value in (origin_axes.x, origin_axes.y, origin_axes.z)
    ]
    area = [float(machine.work_area.x), float(machine.work_area.y),
            float(machine.work_area.z)]
    envelope_upper = [origin[index] + area[index] for index in range(3)]
    bounds = toolpath_payload.get("stats", {}).get("bounds", {})
    low = list(bounds.get("min") or [None, None, None])
    high = list(bounds.get("max") or [None, None, None])
    violations = []
    for index, axis in enumerate(("x", "y", "z")):
        if low[index] is None or high[index] is None:
            continue
        low_value = float(low[index])
        high_value = float(high[index])
        if low_value < origin[index] - 1e-6:
            violations.append({"axis": axis, "side": "min",
                               "excess": round(origin[index] - low_value, 4)})
        if high_value > envelope_upper[index] + 1e-6:
            violations.append({"axis": axis, "side": "max",
                               "excess": round(high_value - envelope_upper[index], 4)})
    return {
        "machine": machine_name,
        "fits": not violations,
        "work_origin": origin,
        "work_area": area,
        "violations": violations,
    }
