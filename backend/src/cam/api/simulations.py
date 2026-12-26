"""Heightmap material-removal simulation endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cam.api.common import get_project_record, get_store, make_asset_resolver
from cam.domain import ProjectDoc
from cam.errors import InvalidDataError
from cam.executor import ExecutionContext, ProgressReporter
from cam.simulation import simulate_toolpath

router = APIRouter(prefix="/api/projects/{project_id}", tags=["simulation"])


class SimulationRequest(BaseModel):
    toolpath: str
    stock: str
    resolution: float | None = None
    tolerance: float | None = None
    models: list[str] | None = None
    machine: str | None = None


@router.post("/simulate")
def run_simulation(project_id: str, payload: SimulationRequest, request: Request):
    """Simulate material removal for a generated toolpath on a stock definition."""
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
    ctx = ExecutionContext(project=doc, asset_resolver=make_asset_resolver(store))
    try:
        return simulate_toolpath(
            ctx, payload.toolpath, stored, payload.stock,
            resolution=payload.resolution, tolerance=payload.tolerance,
            models=payload.models, machine_name=payload.machine,
            progress=ProgressReporter())
    except InvalidDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
