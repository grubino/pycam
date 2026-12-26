"""Built-in machine/material presets and the feeds & speeds advisor.

The presets are templates offered by the UI when adding machines or materials
to a project.  They are plain dictionaries validated later by ``MachineDef`` /
``MaterialDef`` when copied into a project document.

The advisor computes recommended spindle speed and feed rate from basic
machining formulas:

* spindle speed (rpm): ``n = 1000 * vc / (pi * D)`` with surface speed ``vc``
  in m/min and tool diameter ``D`` in mm
* chip load (mm/tooth): ``fz = chipload_factor * D * operation_factor``
* feed rate (mm/min): ``vf = n * flutes * fz`` (clamped to machine limits)
* plunge feed rate: ``plunge = 0.4 * vf``
* step-down: ``ap = D * step_down_factor`` (operation dependent)
"""

from __future__ import annotations

import copy
import math

from cam.errors import InvalidDataError

MACHINE_PRESETS = {
    "desktop_router": {
        "work_area": {"x": 300, "y": 200, "z": 80},
        "work_origin": {"x": 0, "y": 0, "z": 0},
        "spindle_speed_min": 10000,
        "spindle_speed_max": 24000,
        "max_feed": 3000,
        "dialect": "linuxcnc",
        "units": "metric_mm",
        "description": "Desktop 3-axis CNC router with a high-speed spindle",
    },
    "bench_mill": {
        "work_area": {"x": 500, "y": 400, "z": 150},
        "work_origin": {"x": 0, "y": 0, "z": 0},
        "spindle_speed_min": 1000,
        "spindle_speed_max": 8000,
        "max_feed": 1500,
        "dialect": "linuxcnc",
        "units": "metric_mm",
        "description": "Benchtop milling machine",
    },
    "vertical_mill": {
        "work_area": {"x": 1000, "y": 600, "z": 200},
        "work_origin": {"x": 0, "y": 0, "z": 0},
        "spindle_speed_min": 500,
        "spindle_speed_max": 12000,
        "max_feed": 6000,
        "dialect": "linuxcnc",
        "units": "metric_mm",
        "description": "General purpose 3-axis vertical milling machine",
    },
}

MATERIAL_PRESETS = {
    "aluminum_6061": {
        "cutting_speed": 250.0,
        "chipload_factor": 0.008,
        "description": "Aluminium 6061 (carbide tooling, flood or mist coolant)",
    },
    "brass": {
        "cutting_speed": 200.0,
        "chipload_factor": 0.007,
        "description": "Free-machining brass",
    },
    "mild_steel": {
        "cutting_speed": 80.0,
        "chipload_factor": 0.005,
        "description": "Mild steel (low-carbon, e.g. 1018 / S235)",
    },
    "stainless_steel": {
        "cutting_speed": 50.0,
        "chipload_factor": 0.004,
        "description": "Stainless steel (e.g. 304 / 316), conservative values",
    },
    "hardwood": {
        "cutting_speed": 300.0,
        "chipload_factor": 0.02,
        "description": "Hardwood (e.g. oak, beech)",
    },
    "plywood": {
        "cutting_speed": 300.0,
        "chipload_factor": 0.025,
        "description": "Plywood / MDF sheet material",
    },
    "acrylic": {
        "cutting_speed": 200.0,
        "chipload_factor": 0.012,
        "description": "Acrylic / PMMA plastic",
    },
    "foam": {
        "cutting_speed": 400.0,
        "chipload_factor": 0.04,
        "description": "Model foam / EPS",
    },
    "fr4_pcb": {
        "cutting_speed": 100.0,
        "chipload_factor": 0.004,
        "description": "FR-4 PCB laminate (small carbide tools)",
    },
}

# Operation dependent factors: chip load multiplier and step-down as a fraction
# of the tool diameter.
OPERATION_FACTORS = {
    "roughing": {"chipload": 1.0, "step_down": 0.5},
    "finishing": {"chipload": 0.7, "step_down": 0.25},
    "engraving": {"chipload": 0.5, "step_down": 0.15},
}

PLUNGE_FEED_FACTOR = 0.4


def get_library():
    """Return the built-in presets (deep copies, safe for API serialization)."""
    return {
        "machines": copy.deepcopy(MACHINE_PRESETS),
        "materials": copy.deepcopy(MATERIAL_PRESETS),
        "operations": sorted(OPERATION_FACTORS.keys()),
    }


def advise_feeds_speeds(tool, material, machine=None, operation="roughing"):
    """Calculate recommended feeds & speeds for a tool/material/machine combination."""
    if operation not in OPERATION_FACTORS:
        raise InvalidDataError(
            "Unknown operation: {} (expected one of: {})".format(
                operation, ", ".join(sorted(OPERATION_FACTORS.keys()))))
    diameter = float(tool.diameter)
    flutes = max(1, int(tool.flutes))
    factors = OPERATION_FACTORS[operation]
    cutting_speed = float(material.cutting_speed)
    chipload_factor = float(material.chipload_factor)

    raw_rpm = 1000.0 * cutting_speed / (math.pi * diameter)
    chip_load = chipload_factor * diameter * factors["chipload"]
    raw_feed = raw_rpm * flutes * chip_load
    raw_step_down = diameter * factors["step_down"]

    warnings = []
    limits = {
        "spindle_clamped": False,
        "feed_clamped": False,
        "spindle_min": None,
        "spindle_max": None,
        "max_feed": None,
    }
    rpm = raw_rpm
    if machine is not None:
        spindle_min = float(machine.spindle_speed_min)
        spindle_max = float(machine.spindle_speed_max)
        max_feed = float(machine.max_feed)
        limits["spindle_min"] = spindle_min
        limits["spindle_max"] = spindle_max
        limits["max_feed"] = max_feed
        if rpm < spindle_min:
            rpm = spindle_min
            limits["spindle_clamped"] = True
            warnings.append(
                "Spindle speed raised from {:.0f} to the machine minimum of {:.0f} rpm".format(
                    raw_rpm, spindle_min))
        elif rpm > spindle_max:
            rpm = spindle_max
            limits["spindle_clamped"] = True
            warnings.append(
                "Spindle speed lowered from {:.0f} to the machine maximum of {:.0f} rpm".format(
                    raw_rpm, spindle_max))
    feed = rpm * flutes * chip_load
    if machine is not None and feed > limits["max_feed"]:
        limits["feed_clamped"] = True
        warnings.append(
            "Feed rate lowered from {:.0f} to the machine maximum of {:.0f} mm/min".format(
                feed, limits["max_feed"]))
        feed = limits["max_feed"]
    plunge = feed * PLUNGE_FEED_FACTOR
    return {
        "operation": operation,
        "tool_params": {"diameter": diameter, "flutes": flutes},
        "material_params": {
            "cutting_speed": cutting_speed,
            "chipload_factor": chipload_factor,
        },
        "operation_factors": {key: float(value) for key, value in factors.items()},
        "chip_load": round(chip_load, 4),
        "raw": {
            "spindle_speed": round(raw_rpm, 1),
            "feed": round(raw_feed, 1),
            "plunge_feedrate": round(raw_feed * PLUNGE_FEED_FACTOR, 1),
            "step_down": round(raw_step_down, 3),
        },
        "recommended": {
            "spindle_speed": round(rpm, 1),
            "feed": round(feed, 1),
            "plunge_feedrate": round(plunge, 1),
            "step_down": round(raw_step_down, 3),
        },
        "limits": limits,
        "warnings": warnings,
    }
