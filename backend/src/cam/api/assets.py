"""Asset endpoints: upload model files (STL/DXF/SVG) and read geometry."""

from __future__ import annotations

import os
import shutil
import uuid

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from cam.api.common import get_store
from cam.api.geometry import describe_model, model_to_geometry
from cam.engine.importers import detect_file_type

router = APIRouter(prefix="/api/assets", tags=["assets"])


@router.get("")
def list_assets(request: Request):
    return get_store(request).list_assets()


@router.post("", status_code=201)
async def upload_asset(request: Request, file: UploadFile = File(...)):
    store = get_store(request)
    filename = os.path.basename(file.filename or "upload")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file upload")
    asset_dir = store.data_dir / "assets" / uuid.uuid4().hex
    asset_dir.mkdir(parents=True, exist_ok=True)
    target = asset_dir / filename
    target.write_bytes(data)
    try:
        detected = detect_file_type(str(target), quiet=True)
        if detected is None:
            raise ValueError(
                "Unsupported file type (expected stl, dxf or svg): {}".format(filename))
        model = detected.importer(detected.uri)
        meta = describe_model(model)
    except Exception as exc:  # noqa: BLE001 - convert import errors to HTTP 400
        shutil.rmtree(asset_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="Failed to import model: {}".format(exc))
    return store.create_asset(filename=filename, path=str(target), kind=detected.extension,
                              size=len(data), meta=meta)


@router.get("/{asset_id}")
def get_asset(asset_id: str, request: Request):
    asset = get_store(request).get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Unknown asset: {}".format(asset_id))
    return asset


@router.get("/{asset_id}/geometry")
def get_asset_geometry(asset_id: str, request: Request):
    store = get_store(request)
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Unknown asset: {}".format(asset_id))
    detected = detect_file_type(asset["path"], quiet=True)
    if detected is None:
        raise HTTPException(status_code=500, detail="Stored asset file is not importable")
    model = detected.importer(detected.uri)
    return model_to_geometry(model)


@router.delete("/{asset_id}", status_code=204)
def delete_asset(asset_id: str, request: Request):
    if not get_store(request).delete_asset(asset_id):
        raise HTTPException(status_code=404, detail="Unknown asset: {}".format(asset_id))
    return None
