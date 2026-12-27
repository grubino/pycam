"""Project model geometry endpoint (resolved + transformed models)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from cam.api.common import get_project_record, get_store, make_asset_resolver
from cam.api.geometry import geometry_response
from cam.domain import ProjectDoc
from cam.errors import InvalidDataError
from cam.executor import ExecutionContext, ProgressReporter, resolve_model
from cam.model_fingerprints import model_fingerprint

router = APIRouter(prefix="/api/projects/{project_id}/models", tags=["models"])


@router.get("/{model_name}/geometry")
def get_model_geometry(project_id: str, model_name: str, request: Request):
    """Return triangle/polygon data for a project model after transformations."""
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    if model_name not in doc.models:
        raise HTTPException(status_code=404, detail="Unknown model: {}".format(model_name))
    fingerprint = model_fingerprint(store, doc, model_name)
    key = ("project-model", project_id, model_name, fingerprint)
    ctx = ExecutionContext(project=doc, asset_resolver=make_asset_resolver(store))

    def load_model():
        try:
            return resolve_model(ctx, model_name, ProgressReporter())
        except InvalidDataError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    return geometry_response(
        key, load_model, request.headers.get("accept-encoding", ""),
        request.headers.get("accept", ""), request.headers.get("if-none-match", ""))
