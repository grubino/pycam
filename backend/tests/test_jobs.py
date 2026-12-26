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
