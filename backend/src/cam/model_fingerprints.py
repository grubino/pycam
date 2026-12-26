"""Recursive fingerprints for project model definitions and their sources.

Used to invalidate cached geometry responses and persisted simulation results
when model definitions, transformations, asset files or local files change.
"""

from __future__ import annotations

import json

from cam.executor import _resolve_file_location
from cam.model_cache import file_fingerprint


def source_fingerprint(store, doc, source, seen):
    if source.type == "asset":
        asset = store.get_asset(source.asset_id) if source.asset_id else None
        return ("asset", source.asset_id,
                file_fingerprint(asset["path"]) if asset is not None else None)
    if source.type in ("file", "url"):
        location = source.location
        if source.type == "file" and location:
            location = _resolve_file_location(location)
        return (source.type, location,
                file_fingerprint(location) if source.type == "file" else None)
    if source.type == "copy":
        return ("copy", model_fingerprint(store, doc, source.original, seen))
    if source.type == "model":
        return ("model", tuple(
            model_fingerprint(store, doc, item, seen) for item in source.items))
    if source.type == "support_bridges":
        return ("support_bridges", tuple(
            model_fingerprint(store, doc, item, seen) for item in source.models))
    return (source.type,)


def model_fingerprint(store, doc, model_name, seen=None):
    if seen is None:
        seen = set()
    model_def = doc.models.get(model_name)
    if model_def is None:
        return (model_name, "missing")
    if model_name in seen:
        return (model_name, "cycle")
    nested = set(seen)
    nested.add(model_name)
    definition = json.dumps(model_def.model_dump(mode="json"), sort_keys=True,
                            separators=(",", ":"))
    return (model_name, definition,
            source_fingerprint(store, doc, model_def.source, nested))


def workspace_fingerprint(store, doc):
    """Fingerprint all project models in deterministic name order."""
    return tuple(
        (name, model_fingerprint(store, doc, name, set()))
        for name in sorted(doc.models))
