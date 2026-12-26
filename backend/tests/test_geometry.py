"""Smoke tests for the ported geometry primitives."""

import math

from cam.engine.geometry import Box3D, Point3D
from cam.engine.geometry.Line import Line
from cam.engine.geometry.Matrix import TRANSFORMATIONS
from cam.engine.geometry.PointUtils import ptransform_by_matrix
from cam.engine.geometry.Triangle import Triangle


def test_triangle_normal_and_area():
    # clockwise ordering as expected by PyCAM
    triangle = Triangle((0, 0, 0), (0, 2, 0), (2, 0, 0))
    assert triangle.maxx == 2
    assert triangle.maxy == 2
    assert triangle.minz == 0
    # right triangle legs: 2 * 2 / 2 = 2
    assert math.isclose(triangle.get_area(), 2.0, rel_tol=1e-9)
    # normal is a unit vector
    nx, ny, nz = triangle.normal[:3]
    assert math.isclose(nx * nx + ny * ny + nz * nz, 1.0, rel_tol=1e-9)


def test_line_intersection():
    line_a = Line((0, 0, 0), (2, 2, 0))
    line_b = Line((0, 2, 0), (2, 0, 0))
    collision, factor = line_a.get_intersection(line_b)
    assert collision is not None
    assert math.isclose(collision[0], 1.0, abs_tol=1e-9)
    assert math.isclose(collision[1], 1.0, abs_tol=1e-9)
    assert math.isclose(factor, 0.5, abs_tol=1e-9)

    # parallel lines have no intersection
    parallel = Line((0, 1, 0), (2, 3, 0))
    assert line_a.get_intersection(parallel) == (None, None)


def test_box3d_center_and_dimensions():
    box = Box3D(Point3D(0, 0, 0), Point3D(2, 4, 6))
    assert tuple(box.get_center()) == (1.0, 2.0, 3.0)
    assert tuple(box.get_dimensions()) == (2, 4, 6)


def test_transform_translation_matrix():
    matrix = ((1, 0, 0, 10), (0, 1, 0, -5), (0, 0, 1, 2))
    assert tuple(ptransform_by_matrix((1, 2, 3), matrix)) == (11.0, -3.0, 5.0)
    # the legacy "z" rotation transformation swaps x/y
    transformed = ptransform_by_matrix((1, 0, 0), TRANSFORMATIONS["z"])
    assert tuple(transformed) == (0.0, -1.0, 0.0)
