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

import numpy as np

from cam.domain import ToolShape
from cam.errors import InvalidDataError
from cam.heightmap import simulate_segments
from cam.engine.toolpath import (MOVE_ARC, MOVE_SAFETY, MOVE_STRAIGHT,
                                 MOVE_STRAIGHT_RAPID)
from cam.executor import (ProgressReporter, resolve_model, resolve_stock_box,
                          resolve_toolpath_source)
from cam.machines import check_machine_envelope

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
        return radius, 0.0, True
    if tool.shape == ToolShape.BALL_NOSE:
        radius_squared = radius * radius

        def ball_profile(distance):
            return radius - np.sqrt(np.maximum(0.0, radius_squared - distance * distance))

        return radius, ball_profile, False
    if tool.shape == ToolShape.TORUS:
        corner = float(tool.toroid_radius)
        if corner <= 0 or corner > radius:
            raise InvalidDataError(
                "Toroid radius must be positive and not larger than the tool radius")
        flat_radius = radius - corner
        corner_squared = corner * corner

        def torus_profile(distance):
            offset = np.maximum(distance - flat_radius, 0.0)
            return corner - np.sqrt(np.maximum(0.0, corner_squared - offset * offset))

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
    """Sweep the cutter along cutting segments, lowering the heightmap."""
    return simulate_segments(segments, lower, upper, nx, ny, cell_x, cell_y,
                             radius, profile, is_flat)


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


def _model_sample_points(model):
    """Return cached ``(x, y, target_z)`` sample arrays for upward triangles."""
    cached = getattr(model, "_simulation_sample_points", None)
    if cached is not None:
        return cached
    triangles = model.triangles()
    empty = np.empty(0, dtype=np.float64)
    if len(triangles) == 0:
        result = (empty, empty, empty)
    else:
        p1 = np.asarray([triangle.p1 for triangle in triangles], dtype=np.float64)
        p2 = np.asarray([triangle.p2 for triangle in triangles], dtype=np.float64)
        p3 = np.asarray([triangle.p3 for triangle in triangles], dtype=np.float64)
        normal_z = np.empty(len(triangles), dtype=np.float64)
        for index, triangle in enumerate(triangles):
            normal = getattr(triangle, "normal", None)
            if normal is not None:
                normal_z[index] = normal[2]
            else:
                # engine triangles store vertices in clockwise order (legacy)
                q1, q2, q3 = triangle.p1, triangle.p2, triangle.p3
                normal_z[index] = -((q2[0] - q1[0]) * (q3[1] - q1[1])
                                    - (q2[1] - q1[1]) * (q3[0] - q1[0]))
        upward = normal_z > 1e-9
        if not upward.any():
            result = (empty, empty, empty)
        else:
            p1 = p1[upward]
            p2 = p2[upward]
            p3 = p3[upward]
            weights = np.asarray(TRIANGLE_SAMPLES, dtype=np.float64)
            weight_a = weights[:, 0][None, :]
            weight_b = weights[:, 1][None, :]
            weight_c = 1.0 - weight_a - weight_b
            sample_x = (p1[:, 0][:, None] * weight_a
                        + p2[:, 0][:, None] * weight_b
                        + p3[:, 0][:, None] * weight_c).ravel()
            sample_y = (p1[:, 1][:, None] * weight_a
                        + p2[:, 1][:, None] * weight_b
                        + p3[:, 1][:, None] * weight_c).ravel()
            target_z = (p1[:, 2][:, None] * weight_a
                        + p2[:, 2][:, None] * weight_b
                        + p3[:, 2][:, None] * weight_c).ravel()
            result = (sample_x, sample_y, target_z)
    try:
        model._simulation_sample_points = result
    except (AttributeError, TypeError):
        pass
    return result


def _verify_models(ctx, model_names, heights, nx, ny, lower, cell_x, cell_y,
                   tolerance, progress):
    """Compare the simulated surface against upward-facing design model samples.

    Only upward-facing triangles are sampled because a heightmap describes the
    visible-from-above surface (vertical walls and overhangs cannot be
    represented in it).  Triangle samples are evaluated with NumPy in bulk.
    """
    heights = np.asarray(heights, dtype=np.float64)
    if heights.ndim == 1:
        heights = heights.reshape((ny, nx))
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
        sample_x, sample_y, target_z = _model_sample_points(model)
        if sample_x.size == 0:
            continue
        center_i = np.rint((sample_x - lower[0]) / cell_x - 0.5).astype(np.int64)
        center_j = np.rint((sample_y - lower[1]) / cell_y - 0.5).astype(np.int64)
        valid = ((center_i >= -1) & (center_i <= nx)
                 & (center_j >= -1) & (center_j <= ny))
        outside_samples += int(np.count_nonzero(~valid))
        if not valid.any():
            continue
        ci = center_i[valid]
        cj = center_j[valid]
        target = target_z[valid]
        sample_count += int(ci.size)
        pad_min = np.full((ny + 4, nx + 4), np.inf, dtype=np.float64)
        pad_max = np.full((ny + 4, nx + 4), -np.inf, dtype=np.float64)
        pad_min[2:ny + 2, 2:nx + 2] = heights
        pad_max[2:ny + 2, 2:nx + 2] = heights
        rows = cj + 2
        cols = ci + 2
        minimum_surface = np.full(ci.shape, np.inf, dtype=np.float64)
        maximum_surface = np.full(ci.shape, -np.inf, dtype=np.float64)
        for delta_i in (-1, 0, 1):
            for delta_j in (-1, 0, 1):
                np.minimum(minimum_surface,
                           pad_min[rows + delta_j, cols + delta_i],
                           out=minimum_surface)
                np.maximum(maximum_surface,
                           pad_max[rows + delta_j, cols + delta_i],
                           out=maximum_surface)
        gouge = target - maximum_surface
        leftover = minimum_surface - target
        gouge_max = float(gouge.max())
        if gouge_max > max_gouge:
            max_gouge = gouge_max
        leftover_max = float(leftover.max())
        if leftover_max > max_leftover:
            max_leftover = leftover_max
        gouge_samples += int(np.count_nonzero(gouge > tolerance))
        leftover_samples += int(np.count_nonzero(leftover > tolerance))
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
        check_machine_envelope(machine_name, machine, toolpath_payload)
        if machine is not None else None)
    cell_area = cell_x * cell_y
    stock_volume = (upper[0] - lower[0]) * (upper[1] - lower[1]) * (upper[2] - lower[2])
    removed_volume = float(np.sum(top_z - heights) * cell_area)
    remaining_volume = float(np.sum(heights - floor_z) * cell_area)
    removed_percent = 100.0 * removed_volume / stock_volume if stock_volume > 0 else 0.0
    heights_flat = heights.ravel()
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
        "heights": [round(float(value), 4) for value in heights_flat],
        "stats": {
            "cells": nx * ny,
            "cutting_moves": cutting_moves,
            "samples": samples,
            "stock_volume": round(stock_volume, 2),
            "removed_volume": round(removed_volume, 2),
            "remaining_volume": round(remaining_volume, 2),
            "removed_percent": round(removed_percent, 2),
            "min_z": round(float(heights.min()), 4),
            "max_z": round(float(heights.max()), 4),
        },
        "verification": verification,
    }
