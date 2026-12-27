"""Heightmap material-removal simulation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from cam.api.common import (get_job_manager, get_project_record, get_store,
                            make_asset_resolver, negotiated_binary_response)
from cam.binary_transport import encode_simulation_result
from cam.domain import ProjectDoc
from cam.errors import InvalidDataError
from cam.executor import ExecutionContext, ProgressReporter
from cam.simulation_service import get_valid_stored_simulation, simulate_or_reuse

router = APIRouter(prefix="/api/projects/{project_id}", tags=["simulation"])


class SimulationRequest(BaseModel):
    toolpath: str
    stock: str
    resolution: float | None = None
    tolerance: float | None = None
    models: list[str] | None = None
    machine: str | None = None


@router.post("/simulate")
def run_simulation(project_id: str, payload: SimulationRequest, request: Request,
                   async_job: bool = Query(False, alias="async")):
    """Simulate material removal (sync result or background job with ``?async=true``)."""
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    if payload.toolpath not in doc.toolpaths:
        raise HTTPException(status_code=404,
                            detail="Unknown toolpath definition: {}".format(payload.toolpath))
    stored = store.get_toolpath(project_id, payload.toolpath)
    if stored is None:
        raise HTTPException(
            status_code=409,
            detail="Toolpath '{}' has not been generated yet".format(payload.toolpath))
    if async_job:
        job = get_job_manager(request).submit("simulate_toolpath", project_id, {
            "project_id": project_id,
            "toolpath": payload.toolpath,
            "stock": payload.stock,
            "resolution": payload.resolution,
            "tolerance": payload.tolerance,
            "models": payload.models,
            "machine": payload.machine,
        })
        return JSONResponse(status_code=202, content=job)
    ctx = ExecutionContext(project=doc, asset_resolver=make_asset_resolver(store))
    try:
        result, _, _ = simulate_or_reuse(
            store, ctx, record, payload.toolpath, stored, payload.stock,
            resolution=payload.resolution, tolerance=payload.tolerance,
            models=payload.models, machine_name=payload.machine,
            progress=ProgressReporter())
    except InvalidDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return result


@router.get("/toolpaths/{toolpath_name}/simulation")
def get_toolpath_simulation(project_id: str, toolpath_name: str, request: Request):
    """Return the stored simulation for a toolpath if it still matches its inputs."""
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    if toolpath_name not in doc.toolpaths:
        raise HTTPException(status_code=404,
                            detail="Unknown toolpath definition: {}".format(toolpath_name))
    stored = store.get_toolpath(project_id, toolpath_name)
    if stored is None:
        raise HTTPException(
            status_code=409,
            detail="Toolpath '{}' has not been generated yet".format(toolpath_name))
    result = get_valid_stored_simulation(
        store, record, doc, toolpath_name, stored)
    if result is None:
        return Response(status_code=204)
    return negotiated_binary_response(result, encode_simulation_result, request)
