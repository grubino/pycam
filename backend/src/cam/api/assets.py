"""Asset endpoints: upload model / G-code files, read geometry and backplots."""

from __future__ import annotations

import os
import shutil
import uuid

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from cam.api.common import (get_settings, get_store, negotiated_binary_response,
                            read_upload_limited)
from cam.api.geometry import describe_model, geometry_response
from cam.binary_transport import encode_backplot
from cam.engine.importers import detect_file_type
from cam.errors import InvalidDataError
from cam.gcode import (GCODE_EXTENSIONS, build_asset_backplot, parse_gcode_file,
                       summarize_backplot)
from cam.model_cache import (file_fingerprint, load_cached_model,
                             store_cached_model)

router = APIRouter(prefix="/api/assets", tags=["assets"])


@router.get("")
def list_assets(request: Request):
    return get_store(request).list_assets()


def _process_uploaded_asset(store, filename, data):
    asset_dir = store.data_dir / "assets" / uuid.uuid4().hex
    asset_dir.mkdir(parents=True, exist_ok=True)
    target = asset_dir / filename
    target.write_bytes(data)
    if filename.lower().endswith(GCODE_EXTENSIONS):
        try:
            parsed = parse_gcode_file(target)
            meta = summarize_backplot(parsed)
        except Exception as exc:  # noqa: BLE001 - convert import errors to HTTP 400
            shutil.rmtree(asset_dir, ignore_errors=True)
            raise HTTPException(status_code=400,
                                detail="Failed to import G-code: {}".format(exc))
        return store.create_asset(filename=filename, path=str(target), kind="gcode",
                                  size=len(data), meta=meta)
    try:
        detected = detect_file_type(str(target), quiet=True)
        if detected is None:
            raise ValueError(
                "Unsupported file type (expected stl, dxf, svg or gcode): {}".format(filename))
        model = detected.importer(detected.uri)
        store_cached_model(str(target), model)
        meta = describe_model(model)
    except Exception as exc:  # noqa: BLE001 - convert import errors to HTTP 400
        shutil.rmtree(asset_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="Failed to import model: {}".format(exc))
    return store.create_asset(filename=filename, path=str(target), kind=detected.extension,
                              size=len(data), meta=meta)


@router.post("", status_code=201)
async def upload_asset(request: Request, file: UploadFile = File(...)):
    store = get_store(request)
    filename = os.path.basename(file.filename or "upload")
    data = await read_upload_limited(file, get_settings(request).max_upload_bytes)
    if not data:
        raise HTTPException(status_code=400, detail="Empty file upload")
    return await run_in_threadpool(_process_uploaded_asset, store, filename, data)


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
    if asset["kind"] == "gcode":
        raise HTTPException(status_code=400,
                            detail="G-code assets have no model geometry; use /backplot")
    key = ("asset", asset["id"], file_fingerprint(asset["path"]))

    def load_model():
        detected = detect_file_type(asset["path"], quiet=True)
        if detected is None:
            raise HTTPException(status_code=500,
                                detail="Stored asset file is not importable")
        return load_cached_model(asset["path"], lambda: detected.importer(detected.uri))

    return geometry_response(
        key, load_model, request.headers.get("accept-encoding", ""),
        request.headers.get("accept", ""), request.headers.get("if-none-match", ""))


@router.get("/{asset_id}/backplot")
def get_asset_backplot(asset_id: str, request: Request):
    """Parse a stored G-code asset into a viewer/timeline backplot payload."""
    store = get_store(request)
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Unknown asset: {}".format(asset_id))
    if asset["kind"] != "gcode":
        raise HTTPException(status_code=400, detail="Asset is not a G-code file")
    try:
        payload = build_asset_backplot(asset)
    except InvalidDataError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return negotiated_binary_response(payload, encode_backplot, request)


@router.delete("/{asset_id}", status_code=204)
def delete_asset(asset_id: str, request: Request):
    if not get_store(request).delete_asset(asset_id):
        raise HTTPException(status_code=404, detail="Unknown asset: {}".format(asset_id))
    return None
