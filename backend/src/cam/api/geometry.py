"""Serialization helpers and response cache for engine model geometry."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import threading
from collections import OrderedDict

from fastapi import Response

from cam.binary_transport import (BINARY_MEDIA_TYPE, encode_model_geometry,
                                  wants_binary)

MAX_CACHE_BYTES = int(
    float(os.environ.get("CAM_GEOMETRY_CACHE_MB", "64")) * 1024 * 1024)
GZIP_MIN_BYTES = int(os.environ.get("CAM_GEOMETRY_GZIP_MIN_BYTES", "4096"))
GZIP_ENABLED = os.environ.get("CAM_GEOMETRY_GZIP", "1") not in ("0", "false", "False")

_CACHE: "OrderedDict[tuple, bytes]" = OrderedDict()
_CACHE_BYTES = 0
_CACHE_LOCK = threading.RLock()
_KEY_LOCKS: dict = {}


def _key_lock(key):
    with _CACHE_LOCK:
        lock = _KEY_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _KEY_LOCKS[key] = lock
        return lock


def accepts_gzip(header):
    """Parse an Accept-Encoding header, respecting q=0 rejections."""
    if not header:
        return False
    explicit = None
    wildcard = False
    for item in header.split(","):
        token, _, params = item.strip().partition(";")
        name = token.strip().lower()
        quality = 1.0
        for param in params.split(";"):
            param_name, _, value = param.partition("=")
            if param_name.strip().lower() == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 1.0
        if name in ("gzip", "x-gzip"):
            explicit = quality > 0
        elif name == "*":
            wildcard = quality > 0
    if explicit is not None:
        return explicit
    return wildcard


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


def geometry_bytes(model):
    """Serialize model geometry into compact JSON response bytes."""
    payload = model_to_geometry(model)
    return json.dumps(payload, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def _cached_bytes(cache_key, builder):
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached is not None:
            _CACHE.move_to_end(cache_key)
            return cached
    lock = _key_lock(cache_key)
    with lock:
        with _CACHE_LOCK:
            cached = _CACHE.get(cache_key)
            if cached is not None:
                _CACHE.move_to_end(cache_key)
                return cached
        content = builder()
        _store_cache_entry(cache_key, content)
        return content


def cached_geometry_bytes(key, builder):
    """Return cached geometry JSON bytes, building them on a cache miss.

    Cache keys include source/definition fingerprints so changed assets or
    transformed model documents never return stale geometry.  A per-key lock
    avoids duplicate expensive builds for concurrent identical requests.
    """
    return _cached_bytes(key, lambda: geometry_bytes(builder()))


def cached_geometry_binary_bytes(key, builder):
    """Return cached binary geometry bytes for a response key."""
    cache_key = ("binary",) + tuple(key) if isinstance(key, tuple) else ("binary", key)
    return _cached_bytes(cache_key, lambda: encode_model_geometry(builder()))


def _store_cache_entry(key, content):
    global _CACHE_BYTES
    if len(content) > MAX_CACHE_BYTES:
        return
    with _CACHE_LOCK:
        existing = _CACHE.pop(key, None)
        if existing is not None:
            _CACHE_BYTES -= len(existing)
        _CACHE[key] = content
        _CACHE_BYTES += len(content)
        while _CACHE_BYTES > MAX_CACHE_BYTES and len(_CACHE) > 1:
            _, evicted = _CACHE.popitem(last=False)
            _CACHE_BYTES -= len(evicted)


def cached_geometry_gzip_bytes(key, raw_bytes):
    """Return cached gzip-compressed geometry bytes for a response key."""
    gzip_key = ("gzip",) + tuple(key) if isinstance(key, tuple) else ("gzip", key)
    with _CACHE_LOCK:
        cached = _CACHE.get(gzip_key)
        if cached is not None:
            _CACHE.move_to_end(gzip_key)
            return cached
    lock = _key_lock(gzip_key)
    with lock:
        with _CACHE_LOCK:
            cached = _CACHE.get(gzip_key)
            if cached is not None:
                _CACHE.move_to_end(gzip_key)
                return cached
        compressed = gzip.compress(raw_bytes, compresslevel=6)
        _store_cache_entry(gzip_key, compressed)
        return compressed


def _etag(key, binary):
    raw = repr((key, binary)).encode("utf-8")
    return '"{}"'.format(hashlib.sha1(raw).hexdigest()[:24])


def geometry_response(key, builder, accept_encoding="", accept="", if_none_match=""):
    """Build a JSON or binary geometry response, optionally gzip-compressed."""
    binary = wants_binary(accept)
    if binary:
        content = cached_geometry_binary_bytes(key, builder)
        media_type = BINARY_MEDIA_TYPE
    else:
        content = cached_geometry_bytes(key, builder)
        media_type = "application/json"
    headers = {
        "Vary": "Accept, Accept-Encoding",
        "ETag": _etag(key, binary),
        "Cache-Control": "no-cache",
    }
    if if_none_match:
        tags = {tag.strip() for tag in if_none_match.split(",")}
        if headers["ETag"] in tags or "*" in tags:
            return Response(status_code=304, headers=headers)
    if (GZIP_ENABLED and len(content) >= GZIP_MIN_BYTES
            and accepts_gzip(accept_encoding)):
        gzip_key = (("binary",) + tuple(key) if binary else key)
        compressed = cached_geometry_gzip_bytes(gzip_key, content)
        headers["Content-Encoding"] = "gzip"
        return Response(content=compressed, media_type=media_type, headers=headers)
    return Response(content=content, media_type=media_type, headers=headers)


def clear_geometry_cache():
    """Drop all cached geometry responses (primarily for tests)."""
    global _CACHE_BYTES
    with _CACHE_LOCK:
        _CACHE.clear()
        _KEY_LOCKS.clear()
        _CACHE_BYTES = 0


def geometry_cache_info():
    with _CACHE_LOCK:
        return {"entries": len(_CACHE), "bytes": _CACHE_BYTES}
