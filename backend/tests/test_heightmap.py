"""Parity tests for the vectorized heightmap sweep against the legacy stamps."""

import math

import numpy as np
import pytest

from cam.domain import ToolDef
from cam.heightmap import simulate_segments
from cam.simulation import _tool_profile


def _reference_simulate(segments, lower, upper, nx, ny, cell_x, cell_y, radius,
                        profile, is_flat):
    """Compact scalar version of the legacy stamping loop."""
    lower_x, lower_y = float(lower[0]), float(lower[1])
    top_z, floor_z = float(upper[2]), float(lower[2])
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
            j_start = max(0, int(math.ceil((ty - radius - lower_y) / cell_y - 0.5)))
            j_end = min(ny - 1, int(math.floor((ty + radius - lower_y) / cell_y - 0.5)))
            for j in range(j_start, j_end + 1):
                dy = ys[j] - ty
                if dy * dy > radius_squared:
                    continue
                half_width = math.sqrt(radius_squared - dy * dy)
                i_start = max(
                    0, int(math.ceil((tx - half_width - lower_x) / cell_x - 0.5)))
                i_end = min(
                    nx - 1, int(math.floor((tx + half_width - lower_x) / cell_x - 0.5)))
                for i in range(i_start, i_end + 1):
                    index = j * nx + i
                    if cut_z < heights[index]:
                        heights[index] = cut_z
            return
        j_start = max(0, int(math.floor((ty - radius - lower_y) / cell_y - 0.5)))
        j_end = min(ny - 1, int(math.ceil((ty + radius - lower_y) / cell_y - 0.5)))
        i_start = max(0, int(math.floor((tx - radius - lower_x) / cell_x - 0.5)))
        i_end = min(nx - 1, int(math.ceil((tx + radius - lower_x) / cell_x - 0.5)))
        for j in range(j_start, j_end + 1):
            dy = ys[j] - ty
            for i in range(i_start, i_end + 1):
                dx = xs[i] - tx
                distance_squared = dx * dx + dy * dy
                if distance_squared > radius_squared:
                    continue
                value = tz + profile(math.sqrt(distance_squared))
                if value < floor_z:
                    value = floor_z
                index = j * nx + i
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
        count = max(1, int(math.ceil(length / step)))
        for index in range(count + 1):
            t = index / count
            stamp(start[0] + dx * t, start[1] + dy * t, start[2] + dz * t)
    return heights, samples


@pytest.mark.parametrize("shape,toroid", [
    ("flat_bottom", None),
    ("ball_nose", None),
    ("torus", 0.55),
])
@pytest.mark.parametrize("segments", [
    [((0.3, 1.1, 4.0), (6.4, 1.1, 4.0)), ((6.4, 1.1, 4.0), (0.3, 1.1, 4.0))],
    [((0.2, 0.2, 5.0), (6.8, 5.2, 2.0)), ((2.0, 4.4, 4.2), (5.0, 0.8, 1.0))],
    [((1.5, 1.5, 4.5), (1.5, 1.5, 1.5)), ((2.0, 2.0, 3.0), (2.0, 2.0, 3.0))],
])
def test_vectorized_heightmap_matches_scalar_reference(shape, toroid, segments):
    tool = ToolDef.model_validate(
        {"shape": shape, "diameter": 3.4, "toroid_radius": toroid})
    radius, profile, is_flat = _tool_profile(tool)
    lower = (-2.0, -1.5, 0.0)
    upper = (8.0, 7.0, 6.0)
    nx, ny = 39, 34
    cell_x, cell_y = 0.26, 0.25
    expected, expected_samples = _reference_simulate(
        segments, lower, upper, nx, ny, cell_x, cell_y, radius, profile, is_flat)
    heights, samples, top_z, floor_z = simulate_segments(
        segments, lower, upper, nx, ny, cell_x, cell_y, radius, profile, is_flat)
    assert samples == expected_samples
    assert top_z == 6.0
    assert floor_z == 0.0
    assert heights.shape == (ny, nx)
    np.testing.assert_allclose(
        heights.ravel(), np.asarray(expected, dtype=np.float64),
        rtol=0.0, atol=1e-12)
