"""SQLite-backed storage for projects, assets, jobs and generated toolpaths."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from cam.domain import ProjectDoc


def _now():
    return datetime.now(timezone.utc).isoformat()


def _safe_filename(name, extension=""):
    """Deterministic filesystem-safe filename derived from an arbitrary name."""
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()
    return digest + extension


class Store:
    """Single-user storage: SQLite database plus a data directory for files."""

    def __init__(self, db_path, data_dir=None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if data_dir is None:
            data_dir = self.db_path.parent / "data"
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def _init_schema(self):
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    data TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS assets (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    path TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    meta TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    project_id TEXT,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress REAL,
                    message TEXT,
                    result TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS toolpaths (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    path TEXT NOT NULL,
                    stats TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(project_id, name)
                );
                """
            )

    # ------------------------------------------------------------------ projects

    def _project_record(self, row):
        return {
            "id": row["id"],
            "name": row["name"],
            "revision": row["revision"],
            "doc": json.loads(row["data"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create_project(self, name, doc=None):
        if doc is None:
            doc = ProjectDoc()
        project_id = uuid.uuid4().hex
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO projects (id, name, data, revision, created_at, updated_at) "
                "VALUES (?, ?, ?, 1, ?, ?)",
                (project_id, name, doc.model_dump_json(), now, now))
        return self.get_project(project_id)

    def list_projects(self):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, revision, created_at, updated_at FROM projects "
                "ORDER BY created_at").fetchall()
        return [dict(row) for row in rows]

    def get_project(self, project_id):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._project_record(row) if row else None

    def update_project(self, project_id, name=None, doc=None):
        existing = self.get_project(project_id)
        if existing is None:
            raise KeyError(project_id)
        new_name = existing["name"] if name is None else name
        new_data = json.dumps(existing["doc"]) if doc is None else doc.model_dump_json()
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE projects SET name = ?, data = ?, revision = revision + 1, "
                "updated_at = ? WHERE id = ?",
                (new_name, new_data, now, project_id))
        return self.get_project(project_id)

    def delete_project(self, project_id):
        existing = self.get_project(project_id)
        if existing is None:
            return False
        with self._connect() as conn:
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.execute("DELETE FROM toolpaths WHERE project_id = ?", (project_id,))
        project_dir = self.data_dir / "projects" / project_id
        if project_dir.exists():
            for path in sorted(project_dir.rglob("*"), reverse=True):
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    path.rmdir()
            project_dir.rmdir()
        return True

    # ------------------------------------------------------------------ assets

    def _asset_record(self, row):
        return {
            "id": row["id"],
            "filename": row["filename"],
            "kind": row["kind"],
            "path": row["path"],
            "size": row["size"],
            "meta": json.loads(row["meta"]),
            "created_at": row["created_at"],
        }

    def create_asset(self, filename, path, kind, size, meta):
        asset_id = uuid.uuid4().hex
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO assets (id, filename, kind, path, size, meta, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (asset_id, filename, kind, str(path), size, json.dumps(meta), _now()))
        return self.get_asset(asset_id)

    def get_asset(self, asset_id):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        return self._asset_record(row) if row else None

    def list_assets(self):
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM assets ORDER BY created_at").fetchall()
        return [self._asset_record(row) for row in rows]

    def delete_asset(self, asset_id):
        asset = self.get_asset(asset_id)
        if asset is None:
            return False
        with self._connect() as conn:
            conn.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        path = Path(asset["path"])
        if path.exists():
            path.unlink()
        return True

    # ------------------------------------------------------------------ jobs

    def _job_record(self, row):
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "kind": row["kind"],
            "status": row["status"],
            "progress": row["progress"],
            "message": row["message"],
            "result": json.loads(row["result"]) if row["result"] else None,
            "error": row["error"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create_job(self, kind, project_id=None):
        job_id = uuid.uuid4().hex
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO jobs (id, project_id, kind, status, created_at, updated_at) "
                "VALUES (?, ?, ?, 'queued', ?, ?)",
                (job_id, project_id, kind, now, now))
        return self.get_job(job_id)

    def update_job(self, job_id, status=None, progress=None, message=None, result=None,
                   error=None):
        fields = []
        values = []
        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if progress is not None:
            fields.append("progress = ?")
            values.append(float(progress))
        if message is not None:
            fields.append("message = ?")
            values.append(message)
        if result is not None:
            fields.append("result = ?")
            values.append(result if isinstance(result, str) else json.dumps(result))
        if error is not None:
            fields.append("error = ?")
            values.append(error)
        fields.append("updated_at = ?")
        values.append(_now())
        values.append(job_id)
        with self._connect() as conn:
            cursor = conn.execute("UPDATE jobs SET " + ", ".join(fields) + " WHERE id = ?",
                                  values)
            if cursor.rowcount == 0:
                raise KeyError(job_id)
        return self.get_job(job_id)

    def get_job(self, job_id):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._job_record(row) if row else None

    def list_jobs(self, project_id=None):
        with self._connect() as conn:
            if project_id is None:
                rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM jobs WHERE project_id = ? ORDER BY created_at DESC",
                    (project_id,)).fetchall()
        return [self._job_record(row) for row in rows]

    # ------------------------------------------------------------------ toolpaths

    def _toolpath_file(self, project_id, name):
        directory = self.data_dir / "projects" / project_id / "toolpaths"
        return directory / _safe_filename(name, ".json")

    def save_toolpath(self, project_id, name, payload):
        path = self._toolpath_file(project_id, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload))
        stats_json = json.dumps(payload.get("stats", {}))
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO toolpaths (id, project_id, name, path, stats, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, name) DO UPDATE SET path = excluded.path, "
                "stats = excluded.stats, created_at = excluded.created_at",
                (uuid.uuid4().hex, project_id, name, str(path), stats_json, now))
        return {"project_id": project_id, "name": name, "stats": payload.get("stats", {})}

    def get_toolpath(self, project_id, name):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT path FROM toolpaths WHERE project_id = ? AND name = ?",
                (project_id, name)).fetchone()
        if row is None:
            return None
        path = Path(row["path"])
        if not path.exists():
            return None
        return json.loads(path.read_text())

    def list_toolpaths(self, project_id):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name, stats, created_at FROM toolpaths WHERE project_id = ? "
                "ORDER BY created_at", (project_id,)).fetchall()
        return [{"name": row["name"], "stats": json.loads(row["stats"]),
                 "created_at": row["created_at"]} for row in rows]

    def delete_toolpath(self, project_id, name):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT path FROM toolpaths WHERE project_id = ? AND name = ?",
                (project_id, name)).fetchone()
            if row is None:
                return False
            conn.execute("DELETE FROM toolpaths WHERE project_id = ? AND name = ?",
                         (project_id, name))
        path = Path(row["path"])
        if path.exists():
            path.unlink()
        return True

    # ------------------------------------------------------------------ export files

    def export_file_path(self, project_id, export_name, extension):
        directory = self.data_dir / "projects" / project_id / "exports"
        directory.mkdir(parents=True, exist_ok=True)
        return directory / _safe_filename(export_name, extension)
