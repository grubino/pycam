"""In-memory cache for imported engine models.

Repeated requests (geometry viewer, simulation, toolpath generation, reports)
all resolve the same asset/file models.  Importing large STL files is
expensive, so parsed models are cached by a local file fingerprint
(absolute path, mtime_ns, size).  Cached models are treated as immutable:
transformations copy the model before modifying it (see executor).
"""

from __future__ import annotations

import os
import threading
from collections import OrderedDict

MAX_CACHE_ENTRIES = 8
MAX_CACHED_ITEMS = 600_000

_CACHE: "OrderedDict[tuple, object]" = OrderedDict()
_CACHE_ITEMS = 0
_LOCK = threading.RLock()
_LOAD_LOCKS: dict[tuple, threading.Lock] = {}


def file_fingerprint(location):
    """Return a stat-based cache key for a local file, or None."""
    try:
        stat = os.stat(location)
    except (OSError, TypeError, ValueError):
        return None
    return (os.path.abspath(str(location)), stat.st_mtime_ns, stat.st_size)


def _item_count(model):
    try:
        return int(len(model))
    except TypeError:
        return 0


def _store_locked(fingerprint, model):
    global _CACHE_ITEMS
    old = _CACHE.pop(fingerprint, None)
    if old is not None:
        _CACHE_ITEMS -= _item_count(old)
    _CACHE[fingerprint] = model
    _CACHE_ITEMS += _item_count(model)
    while len(_CACHE) > MAX_CACHE_ENTRIES or (
            _CACHE_ITEMS > MAX_CACHED_ITEMS and len(_CACHE) > 1):
        _, evicted = _CACHE.popitem(last=False)
        _CACHE_ITEMS -= _item_count(evicted)


def get_cached_model(location):
    """Return a cached model for a local path, or None."""
    fingerprint = file_fingerprint(location)
    if fingerprint is None:
        return None
    with _LOCK:
        model = _CACHE.get(fingerprint)
        if model is not None:
            _CACHE.move_to_end(fingerprint)
        return model


def store_cached_model(location, model):
    """Store an already imported model under its file fingerprint."""
    if model is None:
        return
    fingerprint = file_fingerprint(location)
    if fingerprint is None:
        return
    with _LOCK:
        _store_locked(fingerprint, model)


def load_cached_model(location, loader):
    """Load a model through the cache, avoiding duplicate concurrent imports."""
    fingerprint = file_fingerprint(location)
    if fingerprint is None:
        return loader()
    with _LOCK:
        cached = _CACHE.get(fingerprint)
        if cached is not None:
            _CACHE.move_to_end(fingerprint)
            return cached
        lock = _LOAD_LOCKS.get(fingerprint)
        if lock is None:
            lock = threading.Lock()
            _LOAD_LOCKS[fingerprint] = lock
    with lock:
        with _LOCK:
            cached = _CACHE.get(fingerprint)
            if cached is not None:
                _CACHE.move_to_end(fingerprint)
                return cached
        model = loader()
        with _LOCK:
            _store_locked(fingerprint, model)
        return model


def clear_model_cache():
    """Clear cached models (primarily useful for tests)."""
    global _CACHE_ITEMS
    with _LOCK:
        _CACHE.clear()
        _CACHE_ITEMS = 0


def cache_info():
    """Return simple cache statistics for diagnostics/tests."""
    with _LOCK:
        return {"entries": len(_CACHE), "items": _CACHE_ITEMS}
