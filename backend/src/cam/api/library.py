"""Library presets (built-in + custom) and feeds & speeds advisor endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cam.api.common import get_project_record, get_store
from cam.domain import MachineDef, MaterialDef, ProcessDef, ProjectDoc
from cam.errors import InvalidDataError
from cam.library import (MACHINE_PRESETS, MATERIAL_PRESETS, PROCESS_PRESETS,
                         PROJECT_TEMPLATES, advise_feeds_speeds, get_library,
                         slugify_name)

router = APIRouter(prefix="/api", tags=["library"])


class AdvisorRequest(BaseModel):
    tool: str
    material: str
    machine: str | None = None
    operation: str = "roughing"


class MachinePresetCreate(BaseModel):
    name: str
    data: MachineDef


class MaterialPresetCreate(BaseModel):
    name: str
    data: MaterialDef


class ProcessPresetCreate(BaseModel):
    name: str
    data: ProcessDef


class TemplateCreate(BaseModel):
    name: str
    description: str = ""
    notes: list[str] | None = None
    doc: ProjectDoc


BUILTIN_LIBRARY = {
    "machine": MACHINE_PRESETS,
    "material": MATERIAL_PRESETS,
    "process": PROCESS_PRESETS,
    "template": PROJECT_TEMPLATES,
}


def _clean_name(name):
    cleaned = name.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Preset name must not be empty")
    if len(cleaned) > 80:
        raise HTTPException(status_code=400, detail="Preset name must be at most 80 characters")
    return cleaned


def _create_custom_item(store, kind, name, data):
    cleaned = _clean_name(name)
    item_id = slugify_name(cleaned)
    if item_id in BUILTIN_LIBRARY[kind]:
        raise HTTPException(
            status_code=409,
            detail="A built-in {} preset with id '{}' already exists".format(kind, item_id))
    for existing in store.list_library_items(kind):
        if existing["id"] == item_id or existing["name"].lower() == cleaned.lower():
            raise HTTPException(
                status_code=409,
                detail="A custom {} preset named '{}' already exists".format(
                    kind, existing["name"]))
    row = store.save_library_item(kind, item_id, cleaned, data)
    return {"id": row["id"], "kind": row["kind"], "name": row["name"], "data": row["data"]}


def _delete_custom_item(store, kind, item_id):
    if not store.delete_library_item(kind, item_id):
        raise HTTPException(
            status_code=404,
            detail="Unknown custom {} preset: {}".format(kind, item_id))
    return None


@router.get("/library")
def library(request: Request):
    """Return built-in and custom presets, templates and supported operations."""
    return get_library(get_store(request).list_library_items())


@router.post("/library/machines", status_code=201)
def create_machine_preset(payload: MachinePresetCreate, request: Request):
    return _create_custom_item(
        get_store(request), "machine", payload.name,
        payload.data.model_dump(mode="json"))


@router.delete("/library/machines/{preset_id}", status_code=204)
def delete_machine_preset(preset_id: str, request: Request):
    return _delete_custom_item(get_store(request), "machine", preset_id)


@router.post("/library/materials", status_code=201)
def create_material_preset(payload: MaterialPresetCreate, request: Request):
    return _create_custom_item(
        get_store(request), "material", payload.name,
        payload.data.model_dump(mode="json"))


@router.delete("/library/materials/{preset_id}", status_code=204)
def delete_material_preset(preset_id: str, request: Request):
    return _delete_custom_item(get_store(request), "material", preset_id)


@router.post("/library/processes", status_code=201)
def create_process_preset(payload: ProcessPresetCreate, request: Request):
    return _create_custom_item(
        get_store(request), "process", payload.name,
        payload.data.model_dump(mode="json"))


@router.delete("/library/processes/{preset_id}", status_code=204)
def delete_process_preset(preset_id: str, request: Request):
    return _delete_custom_item(get_store(request), "process", preset_id)


@router.post("/library/templates", status_code=201)
def create_project_template(payload: TemplateCreate, request: Request):
    cleaned = _clean_name(payload.name)
    description = payload.description.strip() or "Custom project template"
    notes = [note for note in (payload.notes or []) if note.strip()]
    data = {
        "name": cleaned,
        "description": description,
        "notes": notes,
        "doc": payload.doc.model_dump(mode="json"),
    }
    return _create_custom_item(get_store(request), "template", cleaned, data)


@router.delete("/library/templates/{template_id}", status_code=204)
def delete_project_template(template_id: str, request: Request):
    return _delete_custom_item(get_store(request), "template", template_id)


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
