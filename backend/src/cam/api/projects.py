"""Project CRUD endpoints (+ legacy YAML flow import)."""

from __future__ import annotations

import re

import yaml
from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, ValidationError

from cam.api.common import (get_project_record, get_settings, get_store,
                            read_upload_limited)
from cam.domain import ProjectDoc
from cam.library import get_project_template

router = APIRouter(prefix="/api/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    name: str | None = None
    doc: ProjectDoc | None = None
    template: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    doc: ProjectDoc | None = None


@router.get("")
def list_projects(request: Request):
    return get_store(request).list_projects()


@router.post("", status_code=201)
def create_project(payload: ProjectCreate, request: Request):
    store = get_store(request)
    if payload.template is not None and payload.doc is not None:
        raise HTTPException(status_code=400,
                            detail="Provide either 'template' or 'doc', not both")
    name = payload.name
    if payload.template is not None:
        template = get_project_template(payload.template, store.list_library_items())
        if template is None:
            raise HTTPException(status_code=404,
                                detail="Unknown project template: {}".format(payload.template))
        doc = ProjectDoc.model_validate(template["doc"])
        if not name:
            name = template.get("name") or "Untitled"
    else:
        doc = payload.doc or ProjectDoc()
    return store.create_project(name or "Untitled", doc)


@router.post("/import-yaml", status_code=201)
async def import_yaml_flow(request: Request, file: UploadFile = File(...),
                           name: str | None = None):
    store = get_store(request)
    content = await read_upload_limited(file, get_settings(request).max_upload_bytes)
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


@router.get("/{project_id}/export-yaml")
def export_project_yaml(project_id: str, request: Request):
    """Export a project document as a legacy-compatible YAML flow file."""
    record = get_project_record(get_store(request), project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    content = yaml.safe_dump(doc.model_dump(mode="json"), sort_keys=False,
                             allow_unicode=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", record["name"]).strip("_.") \
        or "project"
    return Response(
        content=content, media_type="application/x-yaml; charset=utf-8",
        headers={"Content-Disposition":
                 'attachment; filename="{}.yaml"'.format(safe_name)})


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
