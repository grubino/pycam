"""Versioned typed-array binary transport for viewer payloads.

Layout (all integers little-endian):
    0..3   magic b"PCBM"
    4      version (1)
    5      kind (1 geometry, 2 toolpath, 3 backplot, 4 simulation)
    6..7   flags (reserved, 0)
    8..11  metadata JSON byte length
    meta   UTF-8 metadata JSON, zero-padded to a 4-byte boundary
    data   buffer payloads, each zero-padded to a 4-byte boundary

The metadata contains a ``buffers`` list with ``name``, ``dtype``, ``count``
and ``offset`` (relative to the start of the data section). Dtype codes are
``f32``, ``f64``, ``u32``, ``u16``, ``u8`` and ``i32``.
"""

from __future__ import annotations

import json
import os
import struct

import numpy as np

MAGIC = b"PCBM"
VERSION = 1
HEADER = struct.Struct("<4sBBHI")
HEADER_SIZE = HEADER.size
ALIGNMENT = 4
BINARY_MEDIA_TYPE = "application/vnd.pycam.binary"

KIND_GEOMETRY = 1
KIND_TOOLPATH = 2
KIND_BACKPLOT = 3
KIND_SIMULATION = 4

DTYPES = {
    "f32": np.dtype("<f4"),
    "f64": np.dtype("<f8"),
    "u32": np.dtype("<u4"),
    "u16": np.dtype("<u2"),
    "u8": np.dtype("<u1"),
    "i32": np.dtype("<i4"),
}


def _dtype_code(array):
    dtype = np.asarray(array).dtype
    if dtype.kind == "f" and dtype.itemsize == 4:
        return "f32"
    if dtype.kind == "f" and dtype.itemsize == 8:
        return "f64"
    if dtype.kind == "u" and dtype.itemsize == 4:
        return "u32"
    if dtype.kind == "u" and dtype.itemsize == 2:
        return "u16"
    if dtype.kind == "u" and dtype.itemsize == 1:
        return "u8"
    if dtype.kind == "i" and dtype.itemsize == 4:
        return "i32"
    raise ValueError("Unsupported binary buffer dtype: {}".format(dtype))


def _pad4(data):
    remainder = len(data) % ALIGNMENT
    return data if remainder == 0 else data + b"\0" * (ALIGNMENT - remainder)


def encode_container(kind, metadata, buffers):
    """Encode metadata JSON and named numpy arrays into a binary container."""
    meta = dict(metadata)
    meta_buffers = []
    payload_parts = []
    offset = 0
    for name, array in buffers:
        code = _dtype_code(array)
        data = np.ascontiguousarray(array).astype(DTYPES[code], copy=False).tobytes()
        meta_buffers.append({
            "name": name,
            "dtype": code,
            "count": int(np.asarray(array).size),
            "offset": offset,
        })
        payload_parts.append(_pad4(data))
        offset += len(payload_parts[-1])
    meta["buffers"] = meta_buffers
    meta_bytes = json.dumps(
        meta, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")
    header = HEADER.pack(MAGIC, VERSION, kind, 0, len(meta_bytes))
    return header + _pad4(meta_bytes) + b"".join(payload_parts)


def decode_container(data):
    """Decode a binary container into ``(metadata, buffers)`` (for tests/tools)."""
    if len(data) < HEADER_SIZE:
        raise ValueError("Truncated binary header")
    magic, version, kind, flags, meta_len = HEADER.unpack_from(data, 0)
    if magic != MAGIC:
        raise ValueError("Invalid binary magic")
    if version != VERSION:
        raise ValueError("Unsupported binary version: {}".format(version))
    meta_start = HEADER_SIZE
    meta_end = meta_start + meta_len
    if meta_end > len(data):
        raise ValueError("Truncated metadata")
    metadata = json.loads(data[meta_start:meta_end].decode("utf-8"))
    data_start = meta_start + len(_pad4(data[meta_start:meta_end]))
    buffers = {}
    for entry in metadata.get("buffers", []):
        dtype = DTYPES.get(entry.get("dtype"))
        if dtype is None:
            raise ValueError("Unknown buffer dtype")
        offset = data_start + int(entry["offset"])
        count = int(entry["count"])
        byte_length = count * dtype.itemsize
        if offset < data_start or offset + byte_length > len(data):
            raise ValueError("Buffer out of range")
        buffers[entry["name"]] = np.frombuffer(
            data, dtype=dtype, count=count, offset=offset)
    return metadata, {"kind": kind, "flags": flags, **buffers}


def wants_binary(accept_header):
    if os.environ.get("CAM_BINARY_TRANSPORT", "1") in ("0", "false", "False"):
        return False
    if not accept_header:
        return False
    for item in accept_header.split(","):
        name = item.split(";", 1)[0].strip().lower()
        if name in (BINARY_MEDIA_TYPE, "application/x-pycam-binary",
                    "application/vnd.pycam.geometry+bin"):
            return True
    return False


def _bounds_dict(model):
    def value(item):
        return None if item is None else float(item)
    return {
        "min": [value(model.minx), value(model.miny), value(model.minz)],
        "max": [value(model.maxx), value(model.maxy), value(model.maxz)],
    }


def encode_model_geometry(model):
    """Encode an engine model as a binary geometry container."""
    bounds = _bounds_dict(model)
    if hasattr(model, "triangles"):
        triangles = model.triangles()
        coords = np.fromiter(
            (float(coord) for triangle in triangles
             for point in (triangle.p1, triangle.p2, triangle.p3)
             for coord in point),
            dtype="<f4", count=len(triangles) * 9)
        metadata = {
            "kind": "geometry",
            "format": "trimesh",
            "bounds": bounds,
            "triangle_count": len(triangles),
        }
        return encode_container(KIND_GEOMETRY, metadata, [("positions", coords)])
    polygons = model.get_polygons()
    coords = []
    offsets = [0]
    closed = []
    for polygon in polygons:
        points = polygon.get_points()
        for point in points:
            coords.extend((float(point[0]), float(point[1]), float(point[2])))
        offsets.append(len(coords) // 3)
        closed.append(1 if polygon.is_closed else 0)
    metadata = {
        "kind": "geometry",
        "format": "polygon",
        "bounds": bounds,
        "polygon_count": len(polygons),
    }
    return encode_container(KIND_GEOMETRY, metadata, [
        ("positions", np.asarray(coords, dtype="<f4")),
        ("offsets", np.asarray(offsets, dtype="<u4")),
        ("closed", np.asarray(closed, dtype="<u1")),
    ])


def _encode_moves(moves):
    actions = np.fromiter(
        (int(step.get("action", 0)) for step in moves),
        dtype="<u1", count=len(moves))
    positions = np.zeros((len(moves), 3), dtype="<f4")
    extra_steps = []
    for index, step in enumerate(moves):
        position = step.get("position")
        if position is not None:
            positions[index] = [
                float(position[0]), float(position[1]), float(position[2])]
        extra = {key: value for key, value in step.items()
                 if key not in ("action", "position")}
        if extra:
            extra_steps.append({"index": index, **extra})
    return actions, positions, extra_steps


def encode_toolpath_result(payload):
    """Encode a serialized toolpath result (moves + stats)."""
    moves = payload.get("moves", [])
    actions, positions, extra_steps = _encode_moves(moves)
    metadata = {
        "kind": "toolpath",
        "stats": payload.get("stats", {}),
        "step_count": len(moves),
        "extra_steps": extra_steps,
    }
    return encode_container(KIND_TOOLPATH, metadata, [
        ("actions", actions), ("positions", positions)])


def encode_backplot(payload):
    """Encode a G-code backplot payload (moves + summary/timeline metadata)."""
    moves = payload.get("moves", [])
    actions, positions, extra_steps = _encode_moves(moves)
    metadata = {
        key: value for key, value in payload.items() if key != "moves"
    }
    metadata["kind"] = "backplot"
    metadata["step_count"] = len(moves)
    metadata["extra_steps"] = extra_steps
    return encode_container(KIND_BACKPLOT, metadata, [
        ("actions", actions), ("positions", positions)])


def encode_simulation_result(result):
    """Encode a simulation result with heights as a Float32 buffer."""
    metadata = {key: value for key, value in result.items() if key != "heights"}
    metadata["kind"] = "simulation"
    heights = np.asarray(result.get("heights", []), dtype="<f4")
    metadata["height_count"] = int(heights.size)
    return encode_container(KIND_SIMULATION, metadata, [("heights", heights)])
