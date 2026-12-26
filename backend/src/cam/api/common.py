"""Shared helpers for API routers."""

from fastapi import HTTPException, Request

from cam.errors import InvalidDataError
from cam.storage import Store


def get_store(request: Request) -> Store:
    return request.app.state.store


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
