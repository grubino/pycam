"""Job status, cancellation and WebSocket progress endpoints."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from cam.api.common import get_job_manager, get_store

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

TERMINAL_STATUSES = ("completed", "failed", "cancelled")


@router.get("")
def list_jobs(request: Request, project_id: str | None = None):
    return get_store(request).list_jobs(project_id)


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
