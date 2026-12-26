"""
Copyright 2013 Lars Kruse <devel@sumpfralle.de>

This file is part of PyCAM.

PyCAM is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

PyCAM is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with PyCAM.  If not, see <http://www.gnu.org/licenses/>.
"""

import math

from cam.engine.geometry.Triangle import Triangle
from cam.engine.cutters.CylindricalCutter import CylindricalCutter
from cam.engine.cutters.SphericalCutter import SphericalCutter
from cam.engine.cutters.ToroidalCutter import ToroidalCutter
from cam_test_case import PycamTestCase


class CylindricalCutterCollisions(PycamTestCase):
    """Cylindrical cutter collisions"""

    def _drop(self, radius, triangle):
        return CylindricalCutter(radius, location=(0, 0, 0)).drop(triangle)

    def test_drop(self):
        """Drop"""
        # flat triangle
        flat_triangle = Triangle((-2, 2, 3), (2, 0, 3), (-2, -2, 3))
        self.assert_vector_equal(self._drop(3, flat_triangle), (0, 0, 3))
        # skewed triangle
        skewed_triangle = Triangle((-2, 2, 1), (2, 0, 3), (-2, -2, 1))
        self.assert_vector_equal(self._drop(1, skewed_triangle), (0, 0, 2.5))
        self.assert_vector_equal(self._drop(1.5, skewed_triangle), (0, 0, 2.75))
        self.assert_vector_equal(self._drop(1.9, skewed_triangle), (0, 0, 2.95))


class SphericalCutterCollisions(PycamTestCase):
    """Spherical cutter collisions"""

    def _drop(self, radius, triangle):
        return SphericalCutter(radius, location=(0, 0, 0)).drop(triangle)

    def test_drop(self):
        """Drop"""
        # flat triangle
        flat_triangle = Triangle((-2, 2, 3), (2, 0, 3), (-2, -2, 3))
        self.assert_vector_equal(self._drop(3, flat_triangle), (0, 0, 3))
        """
        Vertical shifting based on angle of skewed triangle:
            radius * (1/math.cos(math.pi/4) - 1)
        """
        # skewed triangle
        factors = {45: (1.0 / math.cos(math.pi / 4) - 1)}
        triangles = {45: Triangle((-2, 2, 1), (2, 0, 5), (-2, -2, 1))}

        def test_skew(radius):
            return self.assert_vector_equal(self._drop(radius, triangles[45]),
                                            (0, 0, 3 + factors[45] * radius))
        test_skew(0.1)
        test_skew(1)
        test_skew(1.9)
        test_skew(2.0)
        test_skew(2.1)


class ToroidalCutterCollisions(PycamTestCase):
    """Toroidal (bull nose) cutter collisions

    Reference values captured from the legacy PyCAM engine to guard parity.
    """

    def _drop(self, radius, minorradius, triangle):
        return ToroidalCutter(radius, minorradius, location=(0, 0, 0)).drop(triangle)

    def test_drop(self):
        flat_triangle = Triangle((-2, 2, 3), (2, 0, 3), (-2, -2, 3))
        self.assert_vector_equal(self._drop(3, 1, flat_triangle), (0, 0, 3))
        self.assert_vector_equal(self._drop(2, 0.5, flat_triangle), (0, 0, 3))
        # skewed triangle
        skew_triangle = Triangle((-2, 2, 1), (2, 0, 5), (-2, -2, 1))
        self.assert_vector_equal(self._drop(3, 1, skew_triangle), (0, 0, 5))
