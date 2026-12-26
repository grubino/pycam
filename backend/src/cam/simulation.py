"""Heightmap material-removal simulation and verification against design models.

The material is represented as a regular heightmap grid over the stock's XY
extent.  Cutting moves sweep the tool footprint (cylindrical, spherical or
toroidal cutter) along straight segments, lowering the heightmap accordingly.
After simulation the remaining surface is compared against the design models
(gouging / leftover material) and optionally checked against the machine work
envelope.
"""

from __future__ import annotations

import math

from cam.domain import ToolShape
from cam.errors import InvalidDataError
from cam.engine.toolpath import (MOVE_ARC, MOVE_SAFETY, MOVE_STRAIGHT,
                                 MOVE_STRAIGHT_RAPID)
from cam.executor import (ProgressReporter, resolve_model, resolve_stock_box,
                          resolve_toolpath_source)

MAX_CELLS_PER_AXIS = 180
MIN_CELLS_PER_AXIS = 16
DEFAULT_TOLERANCE = 0.5
# Approximate upper bound for stamp-cell update operations; keeps interactive
# response times for the synchronous simulation endpoint.
WORK_BUDGET = 3_000_000.0
# Barycentric sample points per triangle: vertices, edge midpoints, centroid.
TRIANGLE_SAMPLES = (
    (0.0, 0.0), (1.0, 0.0), (0.0, 1.0),
    (0.5, 0.5), (0.5, 0.0), (0.0, 0.5),
    (1.0 / 3.0, 1.0 / 3.0),
)


def _cutting_segments(moves):
    """Extract cutting sweep segments from serialized toolpath moves."""
    segments = []
    cutting_moves = 0
    current = None
    for step in moves:
        action = step.get("action")
        if action == MOVE_SAFETY:
            current = None
            continue
        position = step.get("position")
        if action not in (MOVE_STRAIGHT, MOVE_STRAIGHT_RAPID, MOVE_ARC) \
                or position is None:
            continue
        point = (float(position[0]), float(position[1]), float(position[2]))
        if action == MOVE_STRAIGHT_RAPID:
            current = point
            continue
        cutting_moves += 1
        if current is None:
            segments.append((point, point))
        else:
            segments.append((current, point))
        current = point
    return segments, cutting_moves


def _tool_profile(tool):
    """Return ``(radius, surface_offset(d), is_flat)`` for the cutter bottom shape.

    ``surface_offset(d)`` is the height of the cutter bottom surface above the
    tool tip at horizontal distance ``d`` from the tool axis.
    """
    radius = float(tool.radius)
    if tool.shape == ToolShape.FLAT_BOTTOM:
        return radius, (lambda distance: 0.0), True
    if tool.shape == ToolShape.BALL_NOSE:
        radius_squared = radius * radius

        def ball_profile(distance):
            return radius - math.sqrt(max(0.0, radius_squared - distance * distance))

        return radius, ball_profile, False
    if tool.shape == ToolShape.TORUS:
        corner = float(tool.toroid_radius)
        if corner <= 0 or corner > radius:
            raise InvalidDataError(
                "Toroid radius must be positive and not larger than the tool radius")
        flat_radius = radius - corner
        corner_squared = corner * corner

        def torus_profile(distance):
            if distance <= flat_radius:
                return 0.0
            offset = distance - flat_radius
            return corner - math.sqrt(max(0.0, corner_squared - offset * offset))

        return radius, torus_profile, False
    raise InvalidDataError("Unknown tool shape: {}".format(tool.shape))


def _choose_grid(lower, upper, radius, path_length, resolution):
    """Pick the heightmap grid size and cell dimensions (adaptive by default)."""
    size_x = upper[0] - lower[0]
    size_y = upper[1] - lower[1]
    max_dim = max(size_x, size_y)
    budget_resolution = (
        math.pi * max(path_length, max_dim) * radius * radius / WORK_BUDGET
    ) ** (1.0 / 3.0)
    if resolution is None:
        resolution = max(max_dim / 140.0, budget_resolution)
    else:
        resolution = float(resolution)
        if resolution <= 0:
            raise InvalidDataError("Simulation resolution must be positive")
        # protect interactive response times from excessively fine requests
        resolution = max(resolution, budget_resolution)
    nx = int(math.ceil(size_x / resolution))
    ny = int(math.ceil(size_y / resolution))
    nx = min(MAX_CELLS_PER_AXIS, max(MIN_CELLS_PER_AXIS, nx))
    ny = min(MAX_CELLS_PER_AXIS, max(MIN_CELLS_PER_AXIS, ny))
    return nx, ny, size_x / nx, size_y / ny


def _simulate_segments(segments, lower, upper, nx, ny, cell_x, cell_y, radius,
                       profile, is_flat):
    """Sweep the cutter along all cutting segments, lowering the heightmap."""
    lower_x = float(lower[0])
    lower_y = float(lower[1])
    top_z = float(upper[2])
    floor_z = float(lower[2])
    heights = [top_z] * (nx * ny)
    xs = [lower_x + (index + 0.5) * cell_x for index in range(nx)]
    ys = [lower_y + (index + 0.5) * cell_y for index in range(ny)]
    radius_squared = radius * radius
    samples = 0

    def stamp(tx, ty, tz):
        nonlocal samples
        samples += 1
        if is_flat:
            cut_z = tz if tz > floor_z else floor_z
            j_start = int(math.ceil((ty - radius - lower_y) / cell_y - 0.5))
            j_end = int(math.floor((ty + radius - lower_y) / cell_y - 0.5))
            if j_start < 0:
                j_start = 0
            if j_end >= ny:
                j_end = ny - 1
            for j in range(j_start, j_end + 1):
                dy = ys[j] - ty
                dy_squared = dy * dy
                if dy_squared > radius_squared:
                    continue
                half_width = math.sqrt(radius_squared - dy_squared)
                i_start = int(math.ceil((tx - half_width - lower_x) / cell_x - 0.5))
                i_end = int(math.floor((tx + half_width - lower_x) / cell_x - 0.5))
                if i_start < 0:
                    i_start = 0
                if i_end >= nx:
                    i_end = nx - 1
                if i_end < i_start:
                    continue
                base = j * nx
                row = heights[base + i_start: base + i_end + 1]
                heights[base + i_start: base + i_end + 1] = [
                    cut_z if value > cut_z else value for value in row]
            return
        j_start = int(math.floor((ty - radius - lower_y) / cell_y - 0.5))
        j_end = int(math.ceil((ty + radius - lower_y) / cell_y - 0.5))
        if j_start < 0:
            j_start = 0
        if j_end >= ny:
            j_end = ny - 1
        i_start = int(math.floor((tx - radius - lower_x) / cell_x - 0.5))
        i_end = int(math.ceil((tx + radius - lower_x) / cell_x - 0.5))
        if i_start < 0:
            i_start = 0
        if i_end >= nx:
            i_end = nx - 1
        for j in range(j_start, j_end + 1):
            dy = ys[j] - ty
            dy_squared = dy * dy
            if dy_squared > radius_squared:
                continue
            base = j * nx
            for i in range(i_start, i_end + 1):
                dx = xs[i] - tx
                distance_squared = dx * dx + dy_squared
                if distance_squared > radius_squared:
                    continue
                value = tz + profile(math.sqrt(distance_squared))
                if value < floor_z:
                    value = floor_z
                index = base + i
                if value < heights[index]:
                    heights[index] = value

    step = min(cell_x, cell_y)
    for start, end in segments:
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        dz = end[2] - start[2]
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if length <= 1e-12:
            stamp(start[0], start[1], start[2])
            continue
        count = int(math.ceil(length / step))
        if count < 1:
            count = 1
        for index in range(count + 1):
            t = index / count
            stamp(start[0] + dx * t, start[1] + dy * t, start[2] + dz * t)
    return heights, samples, top_z, floor_z


def _height_extremes(heights, nx, ny, lower, cell_x, cell_y, x, y):
    """Return ``(min, max)`` heightmap value around (x, y) or None if outside.

    A 3x3 cell neighborhood is used so that model samples on vertical walls
    (where a heightmap cannot represent the step) are compared against the
    nearby interior surface instead of producing discretization artifacts.
    """
    center_i = int(round((x - lower[0]) / cell_x - 0.5))
    center_j = int(round((y - lower[1]) / cell_y - 0.5))
    minimum = None
    maximum = None
    for j in range(center_j - 1, center_j + 2):
        if j < 0 or j >= ny:
            continue
        base = j * nx
        for i in range(center_i - 1, center_i + 2):
            if i < 0 or i >= nx:
                continue
            value = heights[base + i]
            if minimum is None or value < minimum:
                minimum = value
            if maximum is None or value > maximum:
                maximum = value
    if minimum is None:
        return None
    return minimum, maximum


def _verify_models(ctx, model_names, heights, nx, ny, lower, cell_x, cell_y,
                   tolerance, progress):
    """Compare the simulated surface against upward-facing design model samples.

    Only upward-facing triangles are sampled because a heightmap describes the
    visible-from-above surface (vertical walls and overhangs cannot be
    represented in it).
    """
    verified_models = []
    skipped_models = []
    sample_count = 0
    outside_samples = 0
    gouge_samples = 0
    leftover_samples = 0
    max_gouge = 0.0
    max_leftover = 0.0
    for name in model_names:
        model = resolve_model(ctx, name, progress)
        if not hasattr(model, "triangles"):
            skipped_models.append(name)
            continue
        verified_models.append(name)
        for triangle in model.triangles():
            p1, p2, p3 = triangle.p1, triangle.p2, triangle.p3
            normal = getattr(triangle, "normal", None)
            if normal is not None:
                normal_z = normal[2]
            else:
                # engine triangles store vertices in clockwise order (legacy)
                normal_z = -((p2[0] - p1[0]) * (p3[1] - p1[1])
                             - (p2[1] - p1[1]) * (p3[0] - p1[0]))
            if normal_z <= 1e-9:
                continue
            for weight_a, weight_b in TRIANGLE_SAMPLES:
                weight_c = 1.0 - weight_a - weight_b
                x = weight_a * p1[0] + weight_b * p2[0] + weight_c * p3[0]
                y = weight_a * p1[1] + weight_b * p2[1] + weight_c * p3[1]
                target_z = weight_a * p1[2] + weight_b * p2[2] + weight_c * p3[2]
                extremes = _height_extremes(
                    heights, nx, ny, lower, cell_x, cell_y, x, y)
                if extremes is None:
                    outside_samples += 1
                    continue
                minimum_surface, maximum_surface = extremes
                sample_count += 1
                gouge = target_z - maximum_surface
                leftover = minimum_surface - target_z
                if gouge > max_gouge:
                    max_gouge = gouge
                if leftover > max_leftover:
                    max_leftover = leftover
                if gouge > tolerance:
                    gouge_samples += 1
                if leftover > tolerance:
                    leftover_samples += 1
    return {
        "tolerance": tolerance,
        "models": verified_models,
        "skipped_models": skipped_models,
        "sample_count": sample_count,
        "outside_stock_samples": outside_samples,
        "gouge_samples": gouge_samples,
        "max_gouge": round(max_gouge, 4),
        "leftover_samples": leftover_samples,
        "max_leftover": round(max_leftover, 4),
        "passed": (gouge_samples == 0) and (leftover_samples == 0),
    }


def _check_machine(machine_name, machine, toolpath_payload):
    """Check the toolpath bounds against the machine work envelope."""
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


def simulate_toolpath(ctx, toolpath_name, toolpath_payload, stock_name,
                      resolution=None, tolerance=None, models=None,
                      machine_name=None, progress=None):
    """Simulate material removal for a stored toolpath on a stock definition.

    ``toolpath_payload`` is the serialized toolpath (``moves`` + ``stats``).
    Returns the heightmap result including verification against the design
    models (default: all project models) and, when a machine is resolvable
    (explicit ``machine_name`` or the task's machine), a work-envelope check.
    """
    if progress is None:
        progress = ProgressReporter()
    stock = ctx.project.stock.get(stock_name)
    if stock is None:
        raise InvalidDataError("Unknown stock: {}".format(stock_name))
    box = resolve_stock_box(ctx, stock_name, progress)
    lower = tuple(float(value) for value in box.lower)
    upper = tuple(float(value) for value in box.upper)
    task, tool = resolve_toolpath_source(ctx, toolpath_name)
    if machine_name is None:
        machine_name = task.machine
    machine = None
    if machine_name:
        machine = ctx.project.machines.get(machine_name)
        if machine is None:
            raise InvalidDataError("Unknown machine: {}".format(machine_name))
    if tolerance is None:
        tolerance = DEFAULT_TOLERANCE
    tolerance = float(tolerance)
    if tolerance < 0:
        raise InvalidDataError("Verification tolerance must not be negative")
    moves = toolpath_payload.get("moves", [])
    segments, cutting_moves = _cutting_segments(moves)
    if not segments:
        raise InvalidDataError("Toolpath '{}' contains no cutting moves".format(toolpath_name))
    radius, profile, is_flat = _tool_profile(tool)
    path_length = 0.0
    for start, end in segments:
        path_length += math.dist(start, end)
    nx, ny, cell_x, cell_y = _choose_grid(lower, upper, radius, path_length, resolution)
    progress(text="Simulating material removal", percent=0)
    heights, samples, top_z, floor_z = _simulate_segments(
        segments, lower, upper, nx, ny, cell_x, cell_y, radius, profile, is_flat)
    progress(text="Verifying simulated surface", percent=80)
    model_names = list(models) if models is not None else list(ctx.project.models)
    verification = _verify_models(
        ctx, model_names, heights, nx, ny, (lower[0], lower[1]), cell_x, cell_y,
        tolerance, progress)
    verification["machine"] = (
        _check_machine(machine_name, machine, toolpath_payload)
        if machine is not None else None)
    cell_area = cell_x * cell_y
    stock_volume = (upper[0] - lower[0]) * (upper[1] - lower[1]) * (upper[2] - lower[2])
    removed_volume = sum(top_z - value for value in heights) * cell_area
    remaining_volume = sum(value - floor_z for value in heights) * cell_area
    removed_percent = 100.0 * removed_volume / stock_volume if stock_volume > 0 else 0.0
    progress(percent=100)
    return {
        "toolpath": toolpath_name,
        "stock": stock_name,
        "material": stock.material,
        "bounds": {
            "min": [lower[0], lower[1], lower[2]],
            "max": [upper[0], upper[1], upper[2]],
        },
        "grid": {
            "nx": nx,
            "ny": ny,
            "cell_size": [round(cell_x, 6), round(cell_y, 6)],
            "lower": [lower[0], lower[1]],
            "top_z": top_z,
            "floor_z": floor_z,
        },
        "heights": [round(value, 4) for value in heights],
        "stats": {
            "cells": nx * ny,
            "cutting_moves": cutting_moves,
            "samples": samples,
            "stock_volume": round(stock_volume, 2),
            "removed_volume": round(removed_volume, 2),
            "remaining_volume": round(remaining_volume, 2),
            "removed_percent": round(removed_percent, 2),
            "min_z": round(min(heights), 4),
            "max_z": round(max(heights), 4),
        },
        "verification": verification,
    }
