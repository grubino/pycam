"""Toolpath generation and result endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from cam.api.common import (get_job_manager, get_project_record, get_store,
                            negotiated_binary_response)
from cam.binary_transport import encode_toolpath_result
from cam.domain import ProjectDoc

router = APIRouter(prefix="/api/projects/{project_id}", tags=["toolpaths"])


@router.post("/toolpaths/{toolpath_name}/generate", status_code=202)
def generate_toolpath(project_id: str, toolpath_name: str, request: Request):
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    if toolpath_name not in doc.toolpaths:
        raise HTTPException(status_code=404,
                            detail="Unknown toolpath definition: {}".format(toolpath_name))
    return get_job_manager(request).submit(
        "generate_toolpath", project_id,
        {"project_id": project_id, "toolpath": toolpath_name})


@router.post("/tasks/{task_name}/generate", status_code=202)
def generate_from_task(project_id: str, task_name: str, request: Request,
                       result_name: str | None = None):
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    if task_name not in doc.tasks:
        raise HTTPException(status_code=404, detail="Unknown task: {}".format(task_name))
    payload = {"project_id": project_id, "task": task_name}
    if result_name:
        payload["name"] = result_name
    return get_job_manager(request).submit("generate_toolpath", project_id, payload)


@router.get("/toolpaths")
def list_toolpath_results(project_id: str, request: Request):
    store = get_store(request)
    get_project_record(store, project_id)
    return store.list_toolpaths(project_id)


@router.get("/toolpaths/{toolpath_name}/result")
def get_toolpath_result(project_id: str, toolpath_name: str, request: Request):
    store = get_store(request)
    get_project_record(store, project_id)
    payload = store.get_toolpath(project_id, toolpath_name)
    if payload is None:
        raise HTTPException(status_code=404,
                            detail="No generated toolpath named '{}'".format(toolpath_name))
    return negotiated_binary_response(payload, encode_toolpath_result, request)


@router.delete("/toolpaths/{toolpath_name}/result", status_code=204)
def delete_toolpath_result(project_id: str, toolpath_name: str, request: Request):
    store = get_store(request)
    get_project_record(store, project_id)
    if not store.delete_toolpath(project_id, toolpath_name):
        raise HTTPException(status_code=404,
                            detail="No generated toolpath named '{}'".format(toolpath_name))
    return None
