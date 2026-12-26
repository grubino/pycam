"""Serialization helpers for engine model geometry (used by assets and models APIs)."""

from __future__ import annotations


def bounds_dict(model):
    def _value(item):
        return None if item is None else float(item)

    return {
        "min": [_value(model.minx), _value(model.miny), _value(model.minz)],
        "max": [_value(model.maxx), _value(model.maxy), _value(model.maxz)],
    }


def describe_model(model):
    """Collect summary metadata for an imported/resolved engine model."""
    meta = {"kind": "trimesh" if hasattr(model, "triangles") else "polygon",
            "bounds": bounds_dict(model)}
    if hasattr(model, "triangles"):
        meta["triangle_count"] = len(model.triangles())
    else:
        polygons = model.get_polygons()
        meta["polygon_count"] = len(polygons)
        meta["line_count"] = sum(len(polygon.get_lines()) for polygon in polygons)
    return meta


def model_to_geometry(model):
    """Serialize an engine model into triangle/polygon payloads for the 3D viewer."""
    bounds = bounds_dict(model)
    if hasattr(model, "triangles"):
        triangles = [[[float(point[0]), float(point[1]), float(point[2])]
                      for point in (triangle.p1, triangle.p2, triangle.p3)]
                     for triangle in model.triangles()]
        return {"kind": "trimesh", "bounds": bounds, "triangles": triangles}
    polygons = [{"points": [[float(point[0]), float(point[1]), float(point[2])]
                            for point in polygon.get_points()],
                 "closed": bool(polygon.is_closed)}
                for polygon in model.get_polygons()]
    return {"kind": "polygon", "bounds": bounds, "polygons": polygons}
