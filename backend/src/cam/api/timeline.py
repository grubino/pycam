"""Kinematics timeline endpoints: per-machine timing and machine comparison."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cam.api.common import get_project_record, get_store, make_asset_resolver
from cam.domain import ProjectDoc
from cam.errors import InvalidDataError
from cam.executor import (ExecutionContext, resolve_toolpath, resolve_toolpath_source,
                          serialize_toolpath)
from cam.engine.toolpath import MOVE_SAFETY
from cam.machines import check_machine_envelope
from cam.timeline import build_timeline, summarize_timeline, tool_info

router = APIRouter(prefix="/api/projects/{project_id}", tags=["timeline"])


class TimelineRequest(BaseModel):
    toolpath: str
    machine: str | None = None
    safety_height: float | None = None


class TimelineCompareRequest(BaseModel):
    toolpath: str
    machines: list[str] | None = None
    safety_height: float | None = None


class ProgramTimelineRequest(BaseModel):
    machine: str | None = None
    safety_height: float | None = None


def _load_context(store, project_id, toolpath_name):
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    if toolpath_name not in doc.toolpaths:
        raise HTTPException(
            status_code=404,
            detail="Unknown toolpath definition: {}".format(toolpath_name))
    stored = store.get_toolpath(project_id, toolpath_name)
    if stored is None:
        raise HTTPException(
            status_code=409,
            detail="Toolpath '{}' has not been generated yet".format(toolpath_name))
    ctx = ExecutionContext(project=doc, asset_resolver=make_asset_resolver(store))
    try:
        task, tool = resolve_toolpath_source(ctx, toolpath_name)
    except InvalidDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return doc, stored, task, tool


@router.post("/timeline")
def timeline(project_id: str, payload: TimelineRequest, request: Request):
    """Build a kinematics timeline for a generated toolpath."""
    store = get_store(request)
    doc, stored, task, tool = _load_context(store, project_id, payload.toolpath)
    machine_name = payload.machine if payload.machine is not None else task.machine
    machine = None
    if machine_name:
        machine = doc.machines.get(machine_name)
        if machine is None:
            raise HTTPException(status_code=400,
                                detail="Unknown machine: {}".format(machine_name))
    try:
        return build_timeline(
            payload.toolpath, stored, tool=tool, tool_name=task.tool,
            machine=machine, machine_name=machine_name,
            safety_height=payload.safety_height)
    except InvalidDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/timeline/compare")
def compare_timelines(project_id: str, payload: TimelineCompareRequest, request: Request):
    """Compare toolpath timing and work-envelope fit across machines."""
    store = get_store(request)
    doc, stored, task, tool = _load_context(store, project_id, payload.toolpath)
    names = list(payload.machines) if payload.machines is not None \
        else list(doc.machines)
    results = []
    for name in names:
        machine = doc.machines.get(name)
        if machine is None:
            raise HTTPException(status_code=400,
                                detail="Unknown machine: {}".format(name))
        try:
            result = build_timeline(
                payload.toolpath, stored, tool=tool, tool_name=task.tool,
                machine=machine, machine_name=name,
                safety_height=payload.safety_height)
        except InvalidDataError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        envelope = check_machine_envelope(name, machine, stored)
        results.append({
            "machine": name,
            "fits": envelope["fits"],
            "violations": envelope["violations"],
            "work_origin": envelope["work_origin"],
            "work_area": envelope["work_area"],
            "safety_height": result["safety_height"],
            **summarize_timeline(result),
        })
    return {
        "toolpath": payload.toolpath,
        "machines": names,
        "safety_height": payload.safety_height,
        "results": results,
    }


@router.post("/programs/{program_name}/timeline")
def program_timeline(project_id: str, program_name: str, payload: ProgramTimelineRequest,
                     request: Request):
    """Build a combined kinematics timeline for a multi-tool program."""
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    program = doc.programs.get(program_name)
    if program is None:
        raise HTTPException(status_code=404,
                            detail="Unknown program: {}".format(program_name))
    if not program.items:
        raise HTTPException(status_code=400,
                            detail="Program '{}' has no toolpaths".format(program_name))
    ctx = ExecutionContext(project=doc, asset_resolver=make_asset_resolver(store))
    machine_name = payload.machine
    moves = []
    tool_infos = {}
    try:
        for index, toolpath_name in enumerate(program.items):
            if toolpath_name not in doc.toolpaths:
                raise InvalidDataError(
                    "Unknown toolpath definition: {}".format(toolpath_name))
            task, tool = resolve_toolpath_source(ctx, toolpath_name)
            toolpath = resolve_toolpath(ctx, toolpath_name)
            serialized = serialize_toolpath(toolpath)
            if index > 0:
                moves.append({"action": MOVE_SAFETY})
            moves.extend(serialized.get("moves", []))
            info = tool_info(tool, task.tool)
            tool_infos[str(info["tool_id"])] = info
            if machine_name is None and task.machine:
                machine_name = task.machine
    except InvalidDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    machine = None
    if machine_name:
        machine = doc.machines.get(machine_name)
        if machine is None:
            raise HTTPException(status_code=400,
                                detail="Unknown machine: {}".format(machine_name))
    try:
        result = build_timeline(
            program_name, {"moves": moves, "stats": {}}, machine=machine,
            machine_name=machine_name, safety_height=payload.safety_height,
            tool_infos=tool_infos)
    except InvalidDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result["program"] = program_name
    result["items"] = list(program.items)
    return result
