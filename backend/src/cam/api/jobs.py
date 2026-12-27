"""Job status, cancellation and WebSocket progress endpoints."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect

from cam.api.auth import is_authenticated
from cam.api.common import get_job_manager, get_store

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

TERMINAL_STATUSES = ("completed", "failed", "cancelled")


@router.get("")
def list_jobs(request: Request, project_id: str | None = None,
              limit: int | None = Query(None, ge=1, le=1000),
              offset: int = Query(0, ge=0)):
    jobs = get_store(request).list_jobs(project_id)
    if offset:
        jobs = jobs[offset:]
    if limit is not None:
        jobs = jobs[:limit]
    return jobs


@router.post("/clear")
def clear_jobs(request: Request, project_id: str | None = None):
    removed = get_store(request).delete_terminal_jobs(project_id)
    return {"removed": removed}


@router.get("/{job_id}")
def get_job(job_id: str, request: Request):
    job = get_store(request).get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown job: {}".format(job_id))
    return job


@router.delete("/{job_id}")
def cancel_job(job_id: str, request: Request):
    job = get_job_manager(request).cancel(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown job: {}".format(job_id))
    return job


@router.websocket("/{job_id}/events")
async def job_events(websocket: WebSocket, job_id: str):
    """Stream job updates until the job reaches a terminal status."""
    settings = websocket.app.state.settings
    if not is_authenticated(websocket.cookies, settings):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    store = websocket.app.state.store
    last_payload = None
    try:
        while True:
            job = store.get_job(job_id)
            if job is None:
                await websocket.send_json({"error": "Unknown job: {}".format(job_id)})
                await websocket.close(code=1008)
                return
            if job != last_payload:
                await websocket.send_json(job)
                last_payload = job
            if job["status"] in TERMINAL_STATUSES:
                break
            await asyncio.sleep(0.15)
        await websocket.close()
    except WebSocketDisconnect:
        pass
