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
import re

from cam.errors import InvalidDataError

MACHINE_PRESETS = {
    "desktop_router": {
        "work_area": {"x": 300, "y": 200, "z": 80},
        "work_origin": {"x": 0, "y": 0, "z": 0},
        "spindle_speed_min": 10000,
        "spindle_speed_max": 24000,
        "max_feed": 3000,
        "rapid_feed": 5000,
        "acceleration": 500,
        "tool_change_time": 10,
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
        "rapid_feed": 3000,
        "acceleration": 300,
        "tool_change_time": 20,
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
        "rapid_feed": 15000,
        "acceleration": 1000,
        "tool_change_time": 8,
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


def _preset(presets, name, **overrides):
    data = copy.deepcopy(presets[name])
    data.update(overrides)
    return data


def _template_tool(diameter, feed, spindle_speed, tool_id=1, flutes=2,
                   shape="flat_bottom", height=15):
    return {
        "shape": shape,
        "tool_id": tool_id,
        "diameter": diameter,
        "radius": diameter / 2.0,
        "toroid_radius": None,
        "height": height,
        "feed": feed,
        "flutes": flutes,
        "spindle": {"speed": spindle_speed, "spin_up_delay": 1.0,
                    "spin_up_enabled": True},
    }


def _template_process(strategy="slice", step_down=1.0, overlap=0.25,
                      grid_direction="x", path_pattern="grid"):
    return {
        "strategy": strategy,
        "milling_style": "ignore",
        "overlap": overlap,
        "step_down": step_down,
        "path_pattern": path_pattern,
        "grid_direction": grid_direction,
        "spiral_direction": "out",
        "rounded_corners": True,
        "radius_compensation": False,
        "trace_models": [],
        "pocketing_type": "none",
    }


def _template_bounds(x_margin="5%", y_margin="5%", upper_z=2):
    return {
        "specification": "margins",
        "reference_models": [],
        "lower": {"x": x_margin, "y": y_margin, "z": 0},
        "upper": {"x": x_margin, "y": y_margin, "z": upper_z},
        "tool_boundary": "along",
    }


def _template_stock(material, margin="10%", upper_z=2):
    return {
        "material": material,
        "specification": "margins",
        "reference_models": [],
        "lower": {"x": margin, "y": margin, "z": 0},
        "upper": {"x": margin, "y": margin, "z": upper_z},
    }


def _template_task(tool, process, bounds, machine):
    # An empty collision_models list lets the UI bind the first imported model.
    return {
        "type": "milling",
        "tool": tool,
        "process": process,
        "bounds": bounds,
        "collision_models": [],
        "machine": machine,
    }


PROCESS_PRESETS = {
    "roughing_zigzag": _template_process(
        strategy="slice", step_down=1.0, overlap=0.3, grid_direction="x",
        path_pattern="grid"),
    "roughing_spiral": _template_process(
        strategy="contour", step_down=1.0, overlap=0.3, path_pattern="spiral"),
    "finishing_slice": _template_process(
        strategy="slice", step_down=0.5, overlap=0.1),
    "surfacing": _template_process(
        strategy="surface", step_down=0.5, overlap=0.2),
    "engraving": _template_process(
        strategy="engrave", step_down=0.2, overlap=0.0),
}


def slugify_name(name):
    """Return a deterministic lowercase identifier for a custom library item."""
    slug = re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")
    return slug or "custom"


def _template_export(items, dialect="linuxcnc", settings="gcode_default", comment=""):
    return {
        "source": {"type": "program", "items": items},
        "format": {"type": "gcode", "dialect": dialect, "filetype": None,
                   "comment": comment, "export_settings": settings},
        "target": {"type": "file", "location": None},
    }


def _template_gcode_settings():
    return {
        "gcode": {
            "safety_height": None,
            "plunge_feedrate": None,
            "step_width": None,
            "corner_style": None,
            "unit": "metric_mm",
        }
    }


# Starter project documents offered when creating a new project.  Model
# dependent references are intentionally left empty (bounds/stock fall back to
# all models, tasks bind to the first imported model in the UI).
PROJECT_TEMPLATES = {
    "aluminum_rough_finish": {
        "name": "Aluminum rough + finish",
        "description": (
            "Two-tool aluminium job on a desktop router: 6 mm flat roughing pass, "
            "3 mm finishing pass and a combined LinuxCNC program."),
        "notes": [
            "Import a 3D model (STL) after creating the project; the template tasks "
            "bind to the first imported model automatically.",
        ],
        "doc": {
            "machines": {"desktop_router": _preset(
                MACHINE_PRESETS, "desktop_router",
                work_origin={"x": -150, "y": -100, "z": 0})},
            "materials": {"aluminum_6061": _preset(MATERIAL_PRESETS, "aluminum_6061")},
            "tools": {
                "roughing_tool": _template_tool(6.0, 1200, 13263, tool_id=1),
                "finishing_tool": _template_tool(3.0, 800, 24000, tool_id=2),
            },
            "processes": {
                "roughing_process": _template_process(step_down=1.0, overlap=0.3),
                "finishing_process": _template_process(step_down=0.5, overlap=0.1),
            },
            "bounds": {
                "roughing_bounds": _template_bounds(),
                "finishing_bounds": _template_bounds(),
            },
            "stock": {"stock": _template_stock("aluminum_6061", upper_z=2)},
            "tasks": {
                "roughing_task": _template_task(
                    "roughing_tool", "roughing_process", "roughing_bounds",
                    "desktop_router"),
                "finishing_task": _template_task(
                    "finishing_tool", "finishing_process", "finishing_bounds",
                    "desktop_router"),
            },
            "toolpaths": {
                "roughing": {"source": {"type": "task", "item": "roughing_task"},
                             "transformations": []},
                "finishing": {"source": {"type": "task", "item": "finishing_task"},
                              "transformations": []},
            },
            "programs": {"program": {
                "items": ["roughing", "finishing"],
                "comment": "Aluminum rough + finish",
            }},
            "export_settings": {"gcode_default": _template_gcode_settings()},
            "exports": {"gcode": _template_export(
                ["program"], comment="Aluminum rough + finish")},
        },
    },
    "wood_profile_grbl": {
        "name": "Wood profiling (GRBL)",
        "description": (
            "GRBL desktop router profile: hardwood, 6 mm 2-flute flat cutter, "
            "slicing pass and .nc G-code export."),
        "notes": [
            "Import a 3D model (STL) after creating the project; the template task "
            "binds to the first imported model automatically.",
        ],
        "doc": {
            "machines": {"grbl_router": _preset(
                MACHINE_PRESETS, "desktop_router", dialect="grbl",
                work_origin={"x": -150, "y": -100, "z": 0},
                description="Desktop 3-axis CNC router (GRBL post processor)")},
            "materials": {"hardwood": _preset(MATERIAL_PRESETS, "hardwood")},
            "tools": {"profile_tool": _template_tool(6.0, 3000, 15915)},
            "processes": {"profile_process": _template_process(
                step_down=1.0, overlap=0.3)},
            "bounds": {"profile_bounds": _template_bounds()},
            "stock": {"stock": _template_stock("hardwood", margin="5%", upper_z=3)},
            "tasks": {"profile_task": _template_task(
                "profile_tool", "profile_process", "profile_bounds", "grbl_router")},
            "toolpaths": {"profile": {
                "source": {"type": "task", "item": "profile_task"},
                "transformations": []}},
            "programs": {"program": {
                "items": ["profile"],
                "comment": "Hardwood profile",
            }},
            "export_settings": {"gcode_default": _template_gcode_settings()},
            "exports": {"gcode": _template_export(
                ["program"], dialect="grbl", comment="Hardwood profile")},
        },
    },
    "steel_facing": {
        "name": "Steel facing (bench mill)",
        "description": (
            "Bench mill facing pass on mild steel: 6 mm flat cutter, surface "
            "strategy and LinuxCNC G-code."),
        "notes": [
            "Import a 3D model (STL) after creating the project; the template task "
            "binds to the first imported model automatically.",
        ],
        "doc": {
            "machines": {"bench_mill": _preset(
                MACHINE_PRESETS, "bench_mill",
                work_origin={"x": -250, "y": -200, "z": 0})},
            "materials": {"mild_steel": _preset(MATERIAL_PRESETS, "mild_steel")},
            "tools": {"facing_tool": _template_tool(6.0, 250, 4244)},
            "processes": {"facing_process": _template_process(
                strategy="surface", step_down=0.5, overlap=0.2)},
            "bounds": {"facing_bounds": _template_bounds(upper_z=0)},
            "stock": {"stock": _template_stock("mild_steel", margin="5%", upper_z=1)},
            "tasks": {"facing_task": _template_task(
                "facing_tool", "facing_process", "facing_bounds", "bench_mill")},
            "toolpaths": {"facing": {
                "source": {"type": "task", "item": "facing_task"},
                "transformations": []}},
            "programs": {"program": {
                "items": ["facing"],
                "comment": "Steel facing",
            }},
            "export_settings": {"gcode_default": _template_gcode_settings()},
            "exports": {"gcode": _template_export(
                ["program"], comment="Steel facing")},
        },
    },
}


def get_library(custom_items=None):
    """Return built-in presets merged with persisted custom items (deep copies)."""
    library = {
        "machines": copy.deepcopy(MACHINE_PRESETS),
        "materials": copy.deepcopy(MATERIAL_PRESETS),
        "processes": copy.deepcopy(PROCESS_PRESETS),
        "operations": sorted(OPERATION_FACTORS.keys()),
        "templates": copy.deepcopy(PROJECT_TEMPLATES),
    }
    custom = {
        "machines": [],
        "materials": [],
        "processes": [],
        "templates": [],
    }
    targets = {
        "machine": "machines",
        "material": "materials",
        "process": "processes",
        "template": "templates",
    }
    for item in custom_items or []:
        target = targets.get(item.get("kind"))
        if target is None:
            continue
        item_id = item.get("id")
        if not item_id or item_id in library[target]:
            continue
        library[target][item_id] = copy.deepcopy(item.get("data"))
        custom[target].append(item_id)
    library["custom"] = custom
    return library


def get_project_template(template_id, custom_items=None):
    """Return a deep copy of a built-in or custom project template, or None."""
    template = PROJECT_TEMPLATES.get(template_id)
    if template is not None:
        return copy.deepcopy(template)
    for item in custom_items or []:
        if item.get("kind") == "template" and item.get("id") == template_id:
            return copy.deepcopy(item.get("data"))
    return None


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
