"""Export endpoints: run an export job and download the generated file."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from cam.api.common import get_job_manager, get_project_record, get_store
from cam.domain import FormatType, ProjectDoc
from cam.executor import GCODE_EXTENSIONS

router = APIRouter(prefix="/api/projects/{project_id}/exports", tags=["exports"])


def _export_extension(export_def) -> str:
    if export_def.format.type == FormatType.GCODE:
        return GCODE_EXTENSIONS.get(export_def.format.dialect, ".ngc")
    return ".stl"


def _download_filename(export_name: str, extension: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", export_name).strip("_") or "export"
    return safe + extension


@router.post("/{export_name}/run")
def run_export_job(project_id: str, export_name: str, request: Request):
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    if export_name not in doc.exports:
        raise HTTPException(status_code=404,
                            detail="Unknown export definition: {}".format(export_name))
    return get_job_manager(request).submit(
        "run_export", project_id,
        {"project_id": project_id, "export_name": export_name})


@router.get("/{export_name}/download")
def download_export(project_id: str, export_name: str, request: Request):
    store = get_store(request)
    record = get_project_record(store, project_id)
    doc = ProjectDoc.model_validate(record["doc"])
    export_def = doc.exports.get(export_name)
    if export_def is None:
        raise HTTPException(status_code=404,
                            detail="Unknown export definition: {}".format(export_name))
    extension = _export_extension(export_def)
    path = store.export_file_path(project_id, export_name, extension)
    if not path.exists():
        raise HTTPException(status_code=404,
                            detail="Export '{}' has not been generated yet".format(export_name))
    media_type = ("text/plain" if export_def.format.type == FormatType.GCODE
                  else "model/stl")
    return FileResponse(path, media_type=media_type,
                        filename=_download_filename(export_name, extension))
