"""Background job execution for toolpaths, exports, simulations and reports.

Jobs are recorded in the SQLite store and - unless ``CAM_SYNC_JOBS=1`` is set -
executed in a separate ``spawn``ed worker process so that CPU-heavy
generation does not block the API event loop.  Progress is written directly
to the job record by the worker; clients can poll or subscribe via WebSocket.
"""

from __future__ import annotations

import logging
import multiprocessing
import os
import signal
import threading
import time
import uuid

from cam.domain import ProjectDoc
from cam.errors import AbortOperationException, InvalidDataError
from cam.executor import (ExecutionContext, ProgressReporter, generate_task_toolpath,
                          resolve_toolpath, run_export, serialize_toolpath)
from cam.reports import (build_verification_report, render_verification_report,
                         verification_report_filename)
from cam.simulation_service import simulate_or_reuse
from cam.storage import Store


_log = logging.getLogger("cam.jobs")


def _asset_resolver(store):
    def resolve(asset_id):
        asset = store.get_asset(asset_id)
        if asset is None:
            raise InvalidDataError("Unknown asset: {}".format(asset_id))
        return asset["path"]
    return resolve


def execute_job(store, kind, payload, report=None, job_id=None):
    """Execute a job synchronously (used by worker processes and sync mode)."""
    project_id = payload.get("project_id")
    record = store.get_project(project_id)
    if record is None:
        raise InvalidDataError("Unknown project: {}".format(project_id))
    project = ProjectDoc.model_validate(record["doc"])
    ctx = ExecutionContext(project=project, asset_resolver=_asset_resolver(store))

    def progress_callback(percent, message):
        if report:
            report(percent=percent, message=message)

    progress = ProgressReporter(progress_callback)

    def ensure_active():
        if job_id is None:
            return
        current = store.get_job(job_id)
        if current is None or current["status"] in ("completed", "failed", "cancelled"):
            raise AbortOperationException("Job was cancelled")

    if kind == "generate_toolpath":
        toolpath_name = payload.get("toolpath")
        task_name = payload.get("task")
        if toolpath_name:
            toolpath = resolve_toolpath(ctx, toolpath_name, progress)
            result_name = toolpath_name
        elif task_name:
            toolpath = generate_task_toolpath(ctx, task_name, progress)
            result_name = payload.get("name") or task_name
        else:
            raise InvalidDataError("Generate job requires 'toolpath' or 'task'")
        toolpath_data = serialize_toolpath(toolpath)
        ensure_active()
        store.save_toolpath(project_id, result_name, toolpath_data)
        return {"project_id": project_id, "toolpath": result_name,
                "stats": toolpath_data["stats"]}
    elif kind == "run_export":
        export_name = payload.get("export_name")
        result = run_export(ctx, export_name, progress)
        extension = "." + result.filename.rsplit(".", 1)[-1] if "." in result.filename else ""
        target_path = store.export_file_path(project_id, export_name, extension)
        ensure_active()
        target_path.write_bytes(result.content)
        return {"project_id": project_id, "export": export_name,
                "filename": result.filename, "size": len(result.content),
                "media_type": result.media_type}
    elif kind == "simulate_toolpath":
        toolpath_name = payload.get("toolpath")
        stock_name = payload.get("stock")
        stored = store.get_toolpath(project_id, toolpath_name)
        if stored is None:
            raise InvalidDataError(
                "Toolpath '{}' has not been generated yet".format(toolpath_name))
        result, _, reused = simulate_or_reuse(
            store, ctx, record, toolpath_name, stored, stock_name,
            resolution=payload.get("resolution"), tolerance=payload.get("tolerance"),
            models=payload.get("models"), machine_name=payload.get("machine"),
            progress=progress, before_store=ensure_active)
        return {
            "project_id": project_id,
            "toolpath": toolpath_name,
            "stock": stock_name,
            "reused": reused,
            "stats": result.get("stats", {}),
            "verification": result.get("verification", {}),
        }
    elif kind == "verification_report":
        toolpath_name = payload.get("toolpath")
        stock_name = payload.get("stock")
        output_format = payload.get("format", "html")
        if output_format not in ("html", "json"):
            raise InvalidDataError(
                "Unsupported verification report format: {}".format(output_format))
        stored = store.get_toolpath(project_id, toolpath_name)
        if stored is None:
            raise InvalidDataError(
                "Toolpath '{}' has not been generated yet".format(toolpath_name))

        def simulation_progress(percent=None, message=None, **kwargs):
            if report:
                mapped = None if percent is None else min(80.0, 0.8 * float(percent))
                report(percent=mapped, message=message)

        simulation, _, reused_simulation = simulate_or_reuse(
            store, ctx, record, toolpath_name, stored, stock_name,
            resolution=payload.get("resolution"), tolerance=payload.get("tolerance"),
            models=payload.get("models"), machine_name=payload.get("machine"),
            progress=ProgressReporter(simulation_progress), before_store=ensure_active)
        ensure_active()
        if report:
            report(percent=85, message="Building verification report")
        verification_report = build_verification_report(
            ctx, record, toolpath_name, stored, stock_name,
            resolution=payload.get("resolution"), tolerance=payload.get("tolerance"),
            models=payload.get("models"), machine_name=payload.get("machine"),
            simulation=simulation)
        content, media_type, extension = render_verification_report(
            verification_report, output_format)
        filename = verification_report_filename(
            record["name"], toolpath_name, output_format)
        report_id = job_id or uuid.uuid4().hex
        report_path = store.report_file_path(project_id, report_id, "." + extension)
        ensure_active()
        temporary = report_path.with_name(report_path.name + ".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(report_path)
        if report:
            report(percent=95, message="Report saved")
        return {
            "project_id": project_id,
            "toolpath": toolpath_name,
            "report_id": report_id,
            "format": output_format,
            "filename": filename,
            "size": len(content.encode("utf-8")),
            "media_type": media_type,
            "reused_simulation": reused_simulation,
        }
    else:
        raise InvalidDataError("Unknown job kind: {}".format(kind))


def _make_reporter(store, job_id):
    """Create a throttled progress reporter bound to a job record."""
    state = {"last_update": 0.0, "last_message": None}

    def report(percent=None, message=None):
        now = time.monotonic()
        if (message == state["last_message"]) and (now - state["last_update"] < 0.25):
            return
        state["last_update"] = now
        state["last_message"] = message
        try:
            store.update_job(job_id, status="running", progress=percent, message=message,
                             only_if_active=True)
        except Exception:
            pass

    return report


def _worker_main(db_path, data_dir, job_id, kind, payload):
    """Entrypoint for the spawned worker process."""
    def _handle_terminate(signum, frame):
        raise KeyboardInterrupt("Worker terminated")

    try:
        signal.signal(signal.SIGTERM, _handle_terminate)
    except (ValueError, OSError):
        pass
    store = Store(db_path, data_dir)
    try:
        store.update_job(job_id, status="running", progress=0.0, only_if_active=True)
        result = execute_job(store, kind, payload, _make_reporter(store, job_id),
                             job_id=job_id)
        store.update_job(job_id, status="completed", progress=100.0, message="Completed",
                         result=result, only_if_active=True)
    except KeyboardInterrupt:
        return
    except Exception as exc:  # noqa: BLE001 - report any failure to the job record
        current = None
        try:
            current = store.get_job(job_id)
        except Exception:
            pass
        if current is not None and current["status"] == "cancelled":
            return
        _log.exception("Job %s failed", job_id)
        try:
            store.update_job(job_id, status="failed",
                             error=str(exc) or exc.__class__.__name__,
                             only_if_active=True)
        except Exception:
            pass


class JobManager:
    """Creates job records and runs them in worker processes (or inline).

    When the environment variable ``CAM_SYNC_JOBS=1`` is set (e.g. for tests),
    jobs run synchronously in the API process.
    """

    def __init__(self, store):
        self.store = store
        self._processes = {}
        self._lock = threading.Lock()

    def submit(self, kind, project_id, payload):
        job = self.store.create_job(kind, project_id)
        job_id = job["id"]
        if os.environ.get("CAM_SYNC_JOBS") == "1":
            self._run_inline(job_id, kind, payload)
            return self.store.get_job(job_id)
        # Mark as running before spawning so the worker cannot complete first and
        # then have its terminal status overwritten by the parent process.
        try:
            self.store.update_job(job_id, status="running")
        except Exception:  # noqa: BLE001 - the worker reports authoritative state
            _log.warning("Could not pre-mark job %s as running", job_id)
        context = multiprocessing.get_context("spawn")
        process = context.Process(
            target=_worker_main,
            args=(str(self.store.db_path), str(self.store.data_dir), job_id, kind,
                  payload),
            name="cam-job-{}".format(job_id[:8]))
        try:
            process.start()
        except Exception as exc:  # noqa: BLE001 - e.g. unusable std streams in daemonized hosts
            _log.exception("Failed to start worker process for job %s", job_id)
            self.store.update_job(
                job_id, status="failed",
                error="Failed to start worker process: {}".format(exc))
            return self.store.get_job(job_id)
        with self._lock:
            self._processes[job_id] = process
        watcher = threading.Thread(target=self._watch_process,
                                   args=(process, job_id), daemon=True)
        watcher.start()
        return self.store.get_job(job_id)

    def _run_inline(self, job_id, kind, payload):
        try:
            self.store.update_job(job_id, status="running", progress=0.0,
                                  only_if_active=True)
            result = execute_job(self.store, kind, payload,
                                 _make_reporter(self.store, job_id), job_id=job_id)
            self.store.update_job(job_id, status="completed", progress=100.0,
                                  message="Completed", result=result,
                                  only_if_active=True)
        except Exception as exc:  # noqa: BLE001 - report any failure to the job record
            _log.exception("Job %s failed", job_id)
            self.store.update_job(job_id, status="failed",
                                  error=str(exc) or exc.__class__.__name__,
                                  only_if_active=True)

    def _watch_process(self, process, job_id):
        process.join()
        with self._lock:
            self._processes.pop(job_id, None)
        job = self.store.get_job(job_id)
        if job is not None and job["status"] not in ("completed", "failed", "cancelled"):
            self.store.update_job(
                job_id, status="failed",
                error="Worker process terminated unexpectedly (exit code {})".format(
                    process.exitcode),
                only_if_active=True)

    def cancel(self, job_id):
        job = self.store.get_job(job_id)
        if job is None:
            return None
        if job["status"] in ("completed", "failed", "cancelled"):
            return job
        with self._lock:
            process = self._processes.pop(job_id, None)
        self.store.update_job(job_id, status="cancelled", message="Cancelled")
        if process is not None and process.is_alive():
            process.terminate()
            process.join(timeout=5)
            if process.is_alive():
                kill = getattr(process, "kill", None)
                if kill is not None:
                    kill()
                    process.join(timeout=2)
        return self.store.get_job(job_id)

    def shutdown(self):
        """Terminate any running worker processes."""
        with self._lock:
            processes = list(self._processes.values())
            self._processes.clear()
        for process in processes:
            if process.is_alive():
                process.terminate()
        for process in processes:
            process.join(timeout=5)
            if process.is_alive():
                kill = getattr(process, "kill", None)
                if kill is not None:
                    kill()
                    process.join(timeout=2)
