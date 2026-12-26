"""Fast unique-vertex lookup for STL import.

The legacy implementation used a pure-Python kd-tree for every vertex lookup,
which made large meshes extremely slow.  This variant uses a spatial hash
with the same nearest-point semantics: a point matches when its squared
distance to an already stored point is strictly below ``tolerance`` (matching
the legacy ``dist < tolerance`` comparison).

The hash grid cell size is ``sqrt(tolerance)`` so that any matching point is
guaranteed to live in one of the 27 neighbouring cells.
"""

import math

from cam.engine.geometry import epsilon

_NEIGHBOUR_OFFSETS = [
    (dx, dy, dz)
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
]


class PointKdtree:

    __slots__ = ["tolerance", "_threshold", "_cell_size", "_buckets",
                 "_fallback_points", "_count"]

    def __init__(self, points=None, cutoff=5, cutoff_distance=0.5, tolerance=epsilon):
        self.tolerance = float(tolerance)
        self._threshold = math.sqrt(self.tolerance) if self.tolerance > 0 else 0.0
        self._cell_size = self._threshold
        self._buckets = {}
        self._fallback_points = []
        self._count = 0
        if points:
            for point in points:
                self._insert(point)

    def _cell(self, x, y, z):
        size = self._cell_size
        return (math.floor(x / size), math.floor(y / size), math.floor(z / size))

    def _insert(self, point):
        x, y, z = point
        if (self._threshold > 0) and math.isfinite(x) and math.isfinite(y) \
                and math.isfinite(z):
            bucket = self._buckets.setdefault(self._cell(x, y, z), [])
            bucket.append(point)
        else:
            self._fallback_points.append(point)
        self._count += 1

    def _nearest(self, x, y, z):
        """Return ``(best_point, best_squared_distance)`` or ``(None, None)``."""
        if self._threshold <= 0:
            return None, None
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            # Invalid coordinates never match (legacy kd-tree distance
            # comparisons with NaN are false).
            return None, None
        cx, cy, cz = self._cell(x, y, z)
        buckets = self._buckets
        best_point = None
        best_distance = self.tolerance
        for dx, dy, dz in _NEIGHBOUR_OFFSETS:
            bucket = buckets.get((cx + dx, cy + dy, cz + dz))
            if not bucket:
                continue
            for point in bucket:
                px, py, pz = point
                ex = px - x
                ey = py - y
                ez = pz - z
                distance = ex * ex + ey * ey + ez * ez
                if distance < best_distance:
                    best_distance = distance
                    best_point = point
        if best_point is None:
            return None, None
        return best_point, best_distance

    def dist(self, n1, n2):
        dx = n1.bound[0] - n2.bound[0]
        dy = n1.bound[1] - n2.bound[1]
        dz = n1.bound[2] - n2.bound[2]
        return dx * dx + dy * dy + dz * dz

    def point(self, x, y, z):
        best_point, _ = self._nearest(x, y, z)
        if best_point is not None:
            return best_point
        # Legacy fallback points (if any) are only consulted if finite lookup
        # did not match; this mirrors the original linear kd-tree query.
        if self._fallback_points:
            best_point = None
            best_distance = self.tolerance
            for point in self._fallback_points:
                ex = point[0] - x
                ey = point[1] - y
                ez = point[2] - z
                distance = ex * ex + ey * ey + ez * ez
                if distance < best_distance:
                    best_distance = distance
                    best_point = point
            if best_point is not None:
                return best_point
        point = (x, y, z)
        self._insert(point)
        return point

