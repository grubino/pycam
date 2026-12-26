"""Vectorized heightmap sweep used by the material-removal simulator.

The functions here preserve the legacy sample spacing (``min(cell_x, cell_y)``)
and circular cutter footprints while evaluating whole grid windows with NumPy
instead of nested Python cell loops.
"""

from __future__ import annotations

import math

import numpy as np


def _clip_window(nx, ny, lower_x, lower_y, cell_x, cell_y, radius, x0, y0, x1, y1):
    xmin = min(x0, x1) - radius
    xmax = max(x0, x1) + radius
    ymin = min(y0, y1) - radius
    ymax = max(y0, y1) + radius
    i0 = max(0, int(math.floor((xmin - lower_x) / cell_x - 0.5)) - 1)
    i1 = min(nx - 1, int(math.ceil((xmax - lower_x) / cell_x - 0.5)) + 1)
    j0 = max(0, int(math.floor((ymin - lower_y) / cell_y - 0.5)) - 1)
    j1 = min(ny - 1, int(math.ceil((ymax - lower_y) / cell_y - 0.5)) + 1)
    if i0 > i1 or j0 > j1:
        return None
    return i0, i1, j0, j1


def _apply(sub, mask, values):
    if mask.any():
        np.minimum(sub, values, out=sub, where=mask)


def _stamp_constant_z(sub, grid_x, grid_y, x0, y0, z0, dx, dy, length, count,
                      radius_squared, profile, is_flat, floor_z):
    """Lower a grid window for a horizontal (constant-z) move.

    Cutter profiles are monotonic in distance, so for constant z the nearest
    sample to each cell yields the minimum candidate height.  This matches the
    discrete legacy stamps exactly without evaluating every sample.
    """
    dx0 = grid_x - x0
    dy0 = grid_y - y0
    if length <= 1e-12:
        distance_squared = dx0 * dx0 + dy0 * dy0
    else:
        length_xy_squared = dx * dx + dy * dy
        if length_xy_squared > 0:
            projection = (dx0 * dx + dy0 * dy) / length_xy_squared
            nearest = np.clip(np.rint(projection * count), 0, count)
            t = nearest / count
            offset_x = dx0 - dx * t
            offset_y = dy0 - dy * t
            distance_squared = offset_x * offset_x + offset_y * offset_y
        else:
            distance_squared = dx0 * dx0 + dy0 * dy0
    mask = distance_squared <= radius_squared
    if is_flat:
        _apply(sub, mask, max(z0, floor_z))
    else:
        values = np.maximum(z0 + profile(np.sqrt(distance_squared)), floor_z)
        _apply(sub, mask, values)


def _stamp_sloped_flat(sub, grid_x, grid_y, x0, y0, z0, dx, dy, dz, count,
                       radius_squared, floor_z):
    """Lower a grid window for a sloped move with a flat cutter.

    For each cell the eligible samples form a contiguous interval along the
    segment; the minimum z in that interval is either the first sample (dz > 0)
    or the last sample (dz < 0).
    """
    dx0 = grid_x - x0
    dy0 = grid_y - y0
    length_xy_squared = dx * dx + dy * dy
    if length_xy_squared <= 1e-24:
        mask = (dx0 * dx0 + dy0 * dy0) <= radius_squared
        _apply(sub, mask, max(min(z0, z0 + dz), floor_z))
        return
    along = dx0 * dx + dy0 * dy
    projection = along / length_xy_squared
    perpendicular_squared = (
        dx0 * dx0 + dy0 * dy0 - along * along / length_xy_squared)
    feasible = perpendicular_squared <= radius_squared
    half_chord = np.sqrt(np.maximum(
        0.0, (radius_squared - perpendicular_squared) / length_xy_squared))
    t_lo = np.maximum(0.0, projection - half_chord)
    t_hi = np.minimum(1.0, projection + half_chord)
    feasible &= t_lo <= t_hi
    if dz > 0:
        nearest = np.ceil(t_lo * count - 1e-12).astype(np.int64)
        adjustment = 1
    else:
        nearest = np.floor(t_hi * count + 1e-12).astype(np.int64)
        adjustment = -1
    np.clip(nearest, 0, count, out=nearest)
    t = nearest / count
    offset_x = dx0 - dx * t
    offset_y = dy0 - dy * t
    distance_squared = offset_x * offset_x + offset_y * offset_y
    covered = feasible & (distance_squared <= radius_squared)
    # Guard floating-point boundary rounding: if the chosen boundary sample is
    # marginally out of range, try the adjacent inward sample.
    retry = feasible & ~covered
    if retry.any():
        alt = np.clip(nearest + adjustment, 0, count)
        alt_t = alt / count
        alt_x = dx0 - dx * alt_t
        alt_y = dy0 - dy * alt_t
        alt_covered = retry & (
            alt_x * alt_x + alt_y * alt_y <= radius_squared)
        cut = np.maximum(z0 + dz * t, floor_z)
        alt_cut = np.maximum(z0 + dz * alt_t, floor_z)
        mask = covered | alt_covered
        values = np.where(alt_covered, alt_cut, cut)
        _apply(sub, mask, values)
        return
    cut = np.maximum(z0 + dz * t, floor_z)
    _apply(sub, covered, cut)


def _stamp_sloped_profile(heights_flat, nx, ny, lower_x, lower_y, cell_x, cell_y,
                          radius_squared, offsets_i, offsets_j, chunk_size,
                          x0, y0, z0, dx, dy, dz, count, profile, floor_z):
    """Batch vectorized stamps for sloped ball/torus moves."""
    t_values = np.arange(count + 1, dtype=np.float64) / max(count, 1)
    tx_all = x0 + dx * t_values
    ty_all = y0 + dy * t_values
    tz_all = z0 + dz * t_values
    for chunk_start in range(0, t_values.size, chunk_size):
        tx = tx_all[chunk_start:chunk_start + chunk_size]
        ty = ty_all[chunk_start:chunk_start + chunk_size]
        tz = tz_all[chunk_start:chunk_start + chunk_size]
        base_i = np.floor((tx - lower_x) / cell_x - 0.5).astype(np.int64)
        base_j = np.floor((ty - lower_y) / cell_y - 0.5).astype(np.int64)
        grid_i = base_i[:, None] + offsets_i[None, :]
        grid_j = base_j[:, None] + offsets_j[None, :]
        in_bounds = ((grid_i >= 0) & (grid_i < nx)
                     & (grid_j >= 0) & (grid_j < ny))
        delta_x = (grid_i + 0.5) * cell_x + lower_x - tx[:, None]
        delta_y = (grid_j + 0.5) * cell_y + lower_y - ty[:, None]
        distance_squared = delta_x * delta_x + delta_y * delta_y
        mask = in_bounds & (distance_squared <= radius_squared)
        if not mask.any():
            continue
        flat_indices = (grid_j * nx + grid_i)[mask]
        values = np.maximum(
            tz[:, None] + profile(np.sqrt(distance_squared)), floor_z)[mask]
        np.minimum.at(heights_flat, flat_indices, values)


def simulate_segments(segments, lower, upper, nx, ny, cell_x, cell_y, radius,
                      profile, is_flat):
    """Sweep the cutter along all cutting segments, lowering the heightmap."""
    lower_x = float(lower[0])
    lower_y = float(lower[1])
    top_z = float(upper[2])
    floor_z = float(lower[2])
    heights = np.full((ny, nx), top_z, dtype=np.float64)
    heights_flat = heights.ravel()
    xs = lower_x + (np.arange(nx, dtype=np.float64) + 0.5) * cell_x
    ys = lower_y + (np.arange(ny, dtype=np.float64) + 0.5) * cell_y
    radius = float(radius)
    radius_squared = radius * radius
    rad_x = int(math.ceil(radius / cell_x)) if radius > 0 else 0
    rad_y = int(math.ceil(radius / cell_y)) if radius > 0 else 0
    offsets_i, offsets_j = np.meshgrid(
        np.arange(-rad_x - 1, rad_x + 2, dtype=np.int64),
        np.arange(-rad_y - 1, rad_y + 2, dtype=np.int64),
        indexing="xy")
    offsets_i = offsets_i.ravel()
    offsets_j = offsets_j.ravel()
    footprint = offsets_i.size
    step = min(cell_x, cell_y)
    chunk_size = max(1, 750_000 // max(footprint, 1))
    samples = 0
    for start, end in segments:
        x0, y0, z0 = float(start[0]), float(start[1]), float(start[2])
        x1, y1, z1 = float(end[0]), float(end[1]), float(end[2])
        dx = x1 - x0
        dy = y1 - y0
        dz = z1 - z0
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if length <= 1e-12:
            count = 0
        else:
            count = int(math.ceil(length / step))
            if count < 1:
                count = 1
        samples += count + 1
        if not is_flat and abs(dz) > 1e-12:
            _stamp_sloped_profile(
                heights_flat, nx, ny, lower_x, lower_y, cell_x, cell_y,
                radius_squared, offsets_i, offsets_j, chunk_size,
                x0, y0, z0, dx, dy, dz, count, profile, floor_z)
            continue
        bounds = _clip_window(nx, ny, lower_x, lower_y, cell_x, cell_y, radius,
                              x0, y0, x1, y1)
        if bounds is None:
            continue
        i0, i1, j0, j1 = bounds
        sub = heights[j0:j1 + 1, i0:i1 + 1]
        grid_x = xs[i0:i1 + 1][None, :]
        grid_y = ys[j0:j1 + 1][:, None]
        if abs(dz) <= 1e-12:
            _stamp_constant_z(
                sub, grid_x, grid_y, x0, y0, z0, dx, dy, length, count,
                radius_squared, profile, is_flat, floor_z)
        else:
            _stamp_sloped_flat(
                sub, grid_x, grid_y, x0, y0, z0, dx, dy, dz, count,
                radius_squared, floor_z)
    return heights, samples, top_z, floor_z
