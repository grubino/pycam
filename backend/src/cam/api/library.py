"""Library presets (built-in + custom) and feeds & speeds advisor endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ValidationError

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


class LibraryImportRequest(BaseModel):
    version: int = 1
    mode: Literal["skip", "replace", "rename"] = "skip"
    items: list[Any]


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


@router.get("/library/export")
def export_library(request: Request):
    """Export custom library presets and project templates as portable JSON."""
    return {
        "version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "items": get_store(request).list_library_items(),
    }


def _validate_import_data(kind, raw_item, name):
    data = raw_item.get("data")
    if kind == "machine":
        return MachineDef.model_validate(data).model_dump(mode="json")
    if kind == "material":
        return MaterialDef.model_validate(data).model_dump(mode="json")
    if kind == "process":
        return ProcessDef.model_validate(data).model_dump(mode="json")
    if not isinstance(data, dict) or "doc" not in data:
        raise ValueError("Template item requires a 'data.doc' document")
    doc = ProjectDoc.model_validate(data["doc"]).model_dump(mode="json")
    notes = [str(note) for note in (data.get("notes") or []) if str(note).strip()]
    return {
        "name": name,
        "description": str(data.get("description") or "Custom project template"),
        "notes": notes,
        "doc": doc,
    }


@router.post("/library/import")
def import_library(payload: LibraryImportRequest, request: Request):
    """Import custom library items with skip/replace/rename conflict handling."""
    store = get_store(request)
    custom = {kind: {} for kind in BUILTIN_LIBRARY}
    for item in store.list_library_items():
        custom.setdefault(item["kind"], {})[item["id"]] = item
    counts = {"imported": 0, "replaced": 0, "renamed": 0, "skipped": 0, "errors": []}

    def names_for(kind):
        return {item["name"].lower() for item in custom.get(kind, {}).values()}

    for position, raw_item in enumerate(payload.items):
        if not isinstance(raw_item, dict):
            counts["errors"].append("Item {} is not an object".format(position))
            continue
        kind = raw_item.get("kind")
        if kind not in BUILTIN_LIBRARY:
            counts["errors"].append(
                "Item {} has unknown kind: {}".format(position, kind))
            continue
        raw_name = str(raw_item.get("name") or "").strip()
        if not raw_name:
            counts["errors"].append("Item {} has no name".format(position))
            continue
        if len(raw_name) > 80:
            counts["errors"].append("Item {} name is too long".format(position))
            continue
        try:
            data = _validate_import_data(kind, raw_item, raw_name)
        except (ValidationError, ValueError, TypeError) as exc:
            counts["errors"].append(
                "Item {} ({}) failed validation: {}".format(position, raw_name, exc))
            continue
        names = names_for(kind)
        base_id = slugify_name(str(raw_item.get("id") or raw_name))
        existing = custom.setdefault(kind, {})
        id_conflict = base_id in BUILTIN_LIBRARY[kind] or base_id in existing
        name_conflict = raw_name.lower() in names
        if not id_conflict and not name_conflict:
            store.save_library_item(kind, base_id, raw_name, data)
            custom.setdefault(kind, {})[base_id] = {
                "id": base_id, "kind": kind, "name": raw_name, "data": data}
            counts["imported"] += 1
            continue
        if payload.mode == "skip":
            counts["skipped"] += 1
            continue
        if payload.mode == "replace" and base_id in existing:
            existing_name = existing[base_id]["name"]
            if kind == "template":
                data["name"] = existing_name
            store.save_library_item(kind, base_id, existing_name, data)
            existing[base_id]["data"] = data
            counts["replaced"] += 1
            continue
        suffix = 2
        while True:
            candidate_id = "{}_{}".format(base_id, suffix)
            candidate_name = "{} ({})".format(raw_name, suffix)
            if (candidate_id not in BUILTIN_LIBRARY[kind]
                    and candidate_id not in existing
                    and candidate_name.lower() not in names):
                break
            suffix += 1
        if kind == "template":
            data["name"] = candidate_name
        store.save_library_item(kind, candidate_id, candidate_name, data)
        existing[candidate_id] = {
            "id": candidate_id, "kind": kind, "name": candidate_name, "data": data}
        counts["renamed"] += 1
    return counts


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
