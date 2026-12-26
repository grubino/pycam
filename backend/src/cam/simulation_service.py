"""Simulation request canonicalization, signatures and persistence helpers.

Persisted simulations are valid only for the exact project revision, model
sources, toolpath result and simulation parameters that produced them.  The
signature covers all of those inputs so stale heightmaps are never reused.
"""

from __future__ import annotations

import hashlib
import json

from cam.model_fingerprints import workspace_fingerprint
from cam.simulation import simulate_toolpath

REQUEST_KEYS = ("toolpath", "stock", "resolution", "tolerance", "models", "machine")


def simulation_request(toolpath, stock, resolution=None, tolerance=None, models=None,
                       machine=None):
    """Return a canonical, JSON-serializable simulation request dictionary."""
    return {
        "toolpath": toolpath,
        "stock": stock,
        "resolution": None if resolution is None else float(resolution),
        "tolerance": None if tolerance is None else float(tolerance),
        "models": None if models is None else list(models),
        "machine": machine,
    }


def _toolpath_digest(toolpath_payload):
    encoded = json.dumps(toolpath_payload, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def simulation_signature(store, record, doc, toolpath_payload, request):
    """Hash of project revision, model fingerprints, toolpath and parameters."""
    normalized = {
        "project_id": record["id"],
        "project_revision": record.get("revision"),
        "models": workspace_fingerprint(store, doc),
        "toolpath_digest": _toolpath_digest(toolpath_payload),
        "request": {key: request.get(key) for key in REQUEST_KEYS},
    }
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def simulate_or_reuse(store, ctx, record, toolpath_name, toolpath_payload, stock_name,
                      resolution=None, tolerance=None, models=None, machine_name=None,
                      progress=None, force=False, before_store=None):
    """Return ``(result, signature, reused)`` using a valid stored simulation.

    A fresh simulation is saved immediately (after ``before_store()`` succeeds,
    allowing jobs to abort storing if they were cancelled).
    """
    request = simulation_request(
        toolpath_name, stock_name, resolution=resolution, tolerance=tolerance,
        models=models, machine=machine_name)
    signature = simulation_signature(store, record, ctx.project, toolpath_payload, request)
    if not force:
        wrapper = store.get_simulation(record["id"], toolpath_name)
        if wrapper is not None and wrapper.get("signature") == signature:
            if progress is not None:
                progress(percent=100, text="Using stored simulation")
            return wrapper.get("result"), signature, True
    result = simulate_toolpath(
        ctx, toolpath_name, toolpath_payload, stock_name,
        resolution=resolution, tolerance=tolerance, models=models,
        machine_name=machine_name, progress=progress)
    if before_store is not None:
        before_store()
    store.save_simulation(record["id"], toolpath_name, signature, request, result)
    return result, signature, False


def get_valid_stored_simulation(store, record, doc, toolpath_name, toolpath_payload):
    """Return the stored simulation result if it still matches the inputs."""
    wrapper = store.get_simulation(record["id"], toolpath_name)
    if wrapper is None:
        return None
    request = wrapper.get("request")
    if not isinstance(request, dict):
        return None
    try:
        signature = simulation_signature(store, record, doc, toolpath_payload, request)
    except (TypeError, ValueError):
        return None
    if signature != wrapper.get("signature"):
        return None
    return wrapper.get("result")
