"""Shared helpers for API routers."""

from fastapi import HTTPException, Request, Response

from cam.binary_transport import BINARY_MEDIA_TYPE, wants_binary
from cam.errors import InvalidDataError
from cam.storage import Store


def negotiated_binary_response(payload, encoder, request: Request):
    """Return binary bytes when the client accepts the PyCAM media type."""
    if wants_binary(request.headers.get("accept", "")):
        return Response(content=encoder(payload), media_type=BINARY_MEDIA_TYPE,
                        headers={"Vary": "Accept"})
    return payload


def get_store(request: Request) -> Store:
    return request.app.state.store


def get_settings(request: Request):
    return request.app.state.settings


async def read_upload_limited(file, max_bytes):
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail="Uploaded file exceeds the configured upload limit ({} MB)".format(
                round(max_bytes / (1024 * 1024), 2)))
    return data


def get_job_manager(request: Request):
    return request.app.state.jobs


def get_project_record(store: Store, project_id: str):
    record = store.get_project(project_id)
    if record is None:
        raise HTTPException(status_code=404,
                            detail="Unknown project: {}".format(project_id))
    return record


def make_asset_resolver(store: Store):
    """Create a resolver mapping asset IDs to stored file paths."""
    def resolve(asset_id):
        asset = store.get_asset(asset_id)
        if asset is None:
            raise InvalidDataError("Unknown asset: {}".format(asset_id))
        return asset["path"]

    return resolve
