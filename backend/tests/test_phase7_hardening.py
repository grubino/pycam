"""Phase 7 hardening tests: auth, limits, lock, migrations, backup, jobs, library."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cam.api.app import create_app
from cam.config import load_settings
from cam.locking import DataDirLockError
from cam.storage import Store

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _client(tmp_path, monkeypatch, **env):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return TestClient(create_app(data_dir=tmp_path / "data"))


def test_settings_validation(monkeypatch, tmp_path):
    monkeypatch.setenv("CAM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CAM_MAX_UPLOAD_MB", "12.5")
    monkeypatch.setenv("CAM_AUTH_TOKEN", "secret")
    monkeypatch.setenv("CAM_ALLOWED_ORIGINS", "https://a.test, https://b.test")
    monkeypatch.setenv("CAM_COOKIE_SECURE", "yes")
    monkeypatch.setenv("CAM_JOB_RETENTION", "15")
    monkeypatch.setenv("CAM_BINARY_TRANSPORT", "0")
    settings = load_settings()
    assert settings.max_upload_bytes == int(12.5 * 1024 * 1024)
    assert settings.auth_required is True
    assert settings.allowed_origins == ("https://a.test", "https://b.test")
    assert settings.cookie_secure is True
    assert settings.job_retention == 15
    assert settings.binary_transport is False
    monkeypatch.setenv("CAM_MAX_UPLOAD_MB", "0")
    with pytest.raises(ValueError):
        load_settings()
    monkeypatch.setenv("CAM_MAX_UPLOAD_MB", "10")
    monkeypatch.setenv("CAM_LOG_FORMAT", "xml")
    with pytest.raises(ValueError):
        load_settings()


def test_optional_token_auth_session_cookie(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, CAM_AUTH_TOKEN="s3cret")
    assert client.get("/api/health").status_code == 200
    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"] == {"database": True, "data_dir": True}
    assert client.get("/api/engine/info").status_code == 401
    status = client.get("/api/auth/status").json()
    assert status == {"auth_required": True, "authenticated": False}
    bad = client.post("/api/auth/session", json={"token": "wrong"})
    assert bad.status_code == 401
    login = client.post("/api/auth/session", json={"token": "s3cret"})
    assert login.status_code == 200
    assert login.json() == {"authenticated": True, "auth_required": True}
    cookie = login.headers.get("set-cookie", "")
    assert "pycam_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert client.get("/api/auth/status").json()["authenticated"] is True
    assert client.get("/api/engine/info").status_code == 200
    assert client.delete("/api/auth/session").status_code == 204
    assert client.get("/api/engine/info").status_code == 401
    # Responses carry security + request headers.
    health = client.get("/api/health", headers={"X-Request-ID": "req-123"})
    assert health.headers["x-request-id"] == "req-123"
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["content-security-policy"] == "frame-ancestors 'none'"
    assert health.headers["cache-control"] == "no-store"


def test_auth_disabled_by_default(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    assert client.get("/api/auth/status").json() == {
        "auth_required": False, "authenticated": True}
    assert client.get("/api/engine/info").status_code == 200
    assert client.post("/api/auth/session", json={"token": "anything"}).status_code == 200


def test_upload_limit_rejects_large_files(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, CAM_MAX_UPLOAD_MB="0.001")
    too_large = client.post("/api/assets", files={
        "file": ("Box0.stl", (FIXTURES / "Box0.stl").read_bytes(), "model/stl")})
    assert too_large.status_code == 413
    yaml_large = client.post("/api/projects/import-yaml", files={
        "file": ("flow.yaml", ("# " + "x" * 2000).encode("utf-8"), "text/yaml")})
    assert yaml_large.status_code == 413


def test_file_access_roots_restrict_local_model_paths(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, CAM_FILE_ACCESS_ROOTS=str(tmp_path / "allowed"))
    allowed_dir = tmp_path / "allowed"
    allowed_dir.mkdir()
    allowed_stl = allowed_dir / "box.stl"
    allowed_stl.write_bytes((FIXTURES / "Box0.stl").read_bytes())
    denied_stl = tmp_path / "secret.stl"
    denied_stl.write_bytes((FIXTURES / "Box0.stl").read_bytes())

    def generate_for(stl):
        project = client.post("/api/projects", json={
            "name": "file-roots", "doc": {
                "models": {"m": {"source": {"type": "file", "location": str(stl)}}},
                "tasks": {"task1": {
                    "tool": "tool1", "process": "process1", "collision_models": ["m"],
                    "toolpath": "tp1", "bounds": "bounds1",
                }},
                "toolpath": {"tp1": {"source": {"type": "task", "task": "task1"}}},
            }}).json()
        response = client.get("/api/projects/{}/models/m/geometry".format(project["id"]))
        if response.status_code == 200:
            return "ok"
        return response.text

    assert generate_for(allowed_stl) == "ok"
    denied = generate_for(denied_stl)
    assert "CAM_FILE_ACCESS_ROOTS" in denied or "outside" in denied.lower()


def test_data_dir_single_writer_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("CAM_SYNC_JOBS", "1")
    monkeypatch.setenv("CAM_MAX_CPUS", "1")
    data_dir = tmp_path / "locked-data"
    first = create_app(data_dir=data_dir)
    with TestClient(first) as client:
        assert client.get("/api/health").status_code == 200
        with pytest.raises(DataDirLockError):
            create_app(data_dir=data_dir)
    # The lock is released when the first app shuts down.
    second = create_app(data_dir=data_dir)
    with TestClient(second) as client:
        assert client.get("/api/health").status_code == 200


def test_migrations_and_backup(tmp_path):
    data_dir = tmp_path / "data"
    store = Store(data_dir / "cam.db", data_dir)
    assert store.schema_version() == 1
    project = store.create_project("Backup me")
    project_file = data_dir / "projects" / project["id"] / "exports" / "file.txt"
    project_file.parent.mkdir(parents=True, exist_ok=True)
    project_file.write_text("export data", encoding="utf-8")

    # Simulate a legacy database without any migration records.
    conn = sqlite3.connect(str(store.db_path))
    try:
        conn.execute("DROP TABLE schema_migrations")
        conn.commit()
    finally:
        conn.close()
    migrated = Store(data_dir / "cam.db", data_dir)
    assert migrated.schema_version() == 1
    assert migrated.get_project(project["id"])["name"] == "Backup me"
    backups = list(data_dir.glob("cam.db.pre-migration-*.bak"))
    assert len(backups) == 1

    destination = tmp_path / "backup"
    migrated.backup_to(destination)
    assert (destination / "cam.db").exists()
    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["schema_version"] == 1
    assert (destination / "projects" / project["id"] / "exports" / "file.txt").read_text(
        encoding="utf-8") == "export data"
    restored = Store(destination / "cam.db", destination)
    assert restored.get_project(project["id"])["name"] == "Backup me"

