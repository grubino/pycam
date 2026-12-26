"""Library presets and feeds & speeds advisor endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cam.api.common import get_project_record, get_store
from cam.domain import ProjectDoc
from cam.errors import InvalidDataError
from cam.library import advise_feeds_speeds, get_library

router = APIRouter(prefix="/api", tags=["library"])


class AdvisorRequest(BaseModel):
    tool: str
    material: str
    machine: str | None = None
    operation: str = "roughing"


@router.get("/library")
def library():
    """Return built-in machine/material presets and supported operations."""
    return get_library()


@router.post("/projects/{project_id}/advisor")
def advisor(project_id: str, payload: AdvisorRequest, request: Request):
    """Calculate recommended feeds & speeds for a tool/material/machine."""
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    tool = doc.tools.get(payload.tool)
    if tool is None:
        raise HTTPException(status_code=404, detail="Unknown tool: {}".format(payload.tool))
    material = doc.materials.get(payload.material)
    if material is None:
        raise HTTPException(status_code=404,
                            detail="Unknown material: {}".format(payload.material))
    machine = None
    if payload.machine:
        machine = doc.machines.get(payload.machine)
        if machine is None:
            raise HTTPException(status_code=404,
                                detail="Unknown machine: {}".format(payload.machine))
    try:
        result = advise_feeds_speeds(tool, material, machine=machine,
                                     operation=payload.operation)
    except InvalidDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "tool": payload.tool,
        "material": payload.material,
        "machine": payload.machine,
        **result,
    }
