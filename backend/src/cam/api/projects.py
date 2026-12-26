"""Project CRUD endpoints (+ legacy YAML flow import)."""

from __future__ import annotations

import yaml
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, ValidationError

from cam.api.common import get_project_record, get_store
from cam.domain import ProjectDoc

router = APIRouter(prefix="/api/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    name: str = "Untitled"
    doc: ProjectDoc | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    doc: ProjectDoc | None = None


@router.get("")
def list_projects(request: Request):
    return get_store(request).list_projects()


@router.post("", status_code=201)
def create_project(payload: ProjectCreate, request: Request):
    store = get_store(request)
    return store.create_project(payload.name, payload.doc or ProjectDoc())


@router.post("/import-yaml", status_code=201)
async def import_yaml_flow(request: Request, file: UploadFile = File(...),
                           name: str | None = None):
    store = get_store(request)
    content = await file.read()
    try:
        parsed = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise HTTPException(status_code=400, detail="Invalid YAML: {}".format(exc))
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=400, detail="YAML flow must be a mapping")
    try:
        doc = ProjectDoc.model_validate(parsed)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid flow description: {}".format(exc))
    project_name = name or ((file.filename or "flow").rsplit(".", 1)[0])
    return store.create_project(project_name, doc)


@router.get("/{project_id}")
def get_project(project_id: str, request: Request):
    return get_project_record(get_store(request), project_id)


@router.put("/{project_id}")
def update_project(project_id: str, payload: ProjectUpdate, request: Request):
    store = get_store(request)
    try:
        return store.update_project(project_id, name=payload.name, doc=payload.doc)
    except KeyError:
        raise HTTPException(status_code=404,
                            detail="Unknown project: {}".format(project_id))


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str, request: Request):
    if not get_store(request).delete_project(project_id):
        raise HTTPException(status_code=404,
                            detail="Unknown project: {}".format(project_id))
    return None
