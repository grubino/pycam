"""Job manager resilience tests (worker spawn failures, status ordering)."""

from __future__ import annotations

import multiprocessing

from cam.jobs import JobManager
from cam.storage import Store


def test_submit_reports_spawn_failure_as_failed_job(tmp_path, monkeypatch):
    monkeypatch.delenv("CAM_SYNC_JOBS", raising=False)
    store = Store(tmp_path / "cam.db", tmp_path)

    class BrokenProcess:
        def start(self):
            raise OSError(9, "Bad file descriptor")

    class BrokenContext:
        def Process(self, *args, **kwargs):  # noqa: N802 - multiprocessing API name
            return BrokenProcess()

    monkeypatch.setattr(
        multiprocessing, "get_context", lambda method: BrokenContext())
    manager = JobManager(store)
    job = manager.submit("generate_toolpath", None, {})
    assert job["status"] == "failed"
    assert "Failed to start worker process" in job["error"]
    stored = store.get_job(job["id"])
    assert stored["status"] == "failed"


def test_cancel_marks_job_cancelled_and_ignores_late_updates(tmp_path):
    store = Store(tmp_path / "cam.db", tmp_path)
    job = store.create_job("generate_toolpath", None)

    class FakeProcess:
        def __init__(self):
            self.alive = True
            self.terminated = False

        def is_alive(self):
            return self.alive

        def terminate(self):
            self.terminated = True
            self.alive = False

        def join(self, timeout=None):
            return None

    process = FakeProcess()
    manager = JobManager(store)
    manager._processes[job["id"]] = process
    cancelled = manager.cancel(job["id"])
    assert cancelled["status"] == "cancelled"
    assert cancelled["message"] == "Cancelled"
    assert process.terminated
    # Late progress/completion/failure updates from a worker must not overwrite
    # the cancellation.
    store.update_job(job["id"], status="running", progress=50.0, only_if_active=True)
    store.update_job(job["id"], status="completed", progress=100.0, only_if_active=True)
    store.update_job(job["id"], status="failed", error="late", only_if_active=True)
    assert store.get_job(job["id"])["status"] == "cancelled"
    # Cancelling a terminal job is a no-op and returns the existing record.
    assert manager.cancel(job["id"])["status"] == "cancelled"


def test_submit_marks_running_before_starting_worker(tmp_path, monkeypatch):
    monkeypatch.delenv("CAM_SYNC_JOBS", raising=False)
    store = Store(tmp_path / "cam.db", tmp_path)
    observed = {}

    class FakeProcess:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            job = store.list_jobs()[0]
            observed["status_before_start"] = job["status"]
            store.update_job(job["id"], status="completed", progress=100.0)

        def join(self):
            return None

        def is_alive(self):
            return False

        @property
        def exitcode(self):
            return 0

    class FakeContext:
        def Process(self, *args, **kwargs):  # noqa: N802 - multiprocessing API name
            return FakeProcess()

    monkeypatch.setattr(
        multiprocessing, "get_context", lambda method: FakeContext())
    manager = JobManager(store)
    job = manager.submit("generate_toolpath", None, {})
    assert observed["status_before_start"] == "running"
    # A fast worker completing before the parent returns must not be overwritten.
    assert job["status"] == "completed"
