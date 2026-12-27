"""Validated runtime settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in ("1", "true", "yes", "on"):
        return True
    if normalized in ("0", "false", "no", "off", ""):
        return False
    raise ValueError("Invalid boolean value for {}: {!r}".format(name, value))


def _env_int(name, default, minimum=0):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(float(raw))
    except ValueError as exc:
        raise ValueError("Invalid integer value for {}: {!r}".format(name, raw)) from exc
    if value < minimum:
        raise ValueError("{} must be at least {}".format(name, minimum))
    return value


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    static_dir: Path
    max_upload_bytes: int = 256 * 1024 * 1024
    auth_token: str | None = None
    allowed_origins: tuple[str, ...] = ()
    log_level: str = "INFO"
    log_format: str = "text"
    cookie_secure: bool = False
    job_retention: int = 200
    binary_transport: bool = True
    file_access_roots: tuple[str, ...] = ()

    @property
    def auth_required(self):
        return bool(self.auth_token)


def load_settings(data_dir=None, static_dir=None):
    configured_data = data_dir if data_dir is not None else os.environ.get("CAM_DATA_DIR")
    if configured_data:
        resolved_data = Path(configured_data)
    else:
        resolved_data = Path(__file__).resolve().parents[3] / "data"
    configured_static = static_dir if static_dir is not None else os.environ.get("CAM_STATIC_DIR")
    if configured_static:
        resolved_static = Path(configured_static)
    else:
        resolved_static = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    max_upload_mb = float(os.environ.get("CAM_MAX_UPLOAD_MB", "256"))
    if max_upload_mb <= 0:
        raise ValueError("CAM_MAX_UPLOAD_MB must be positive")
    origins = tuple(
        origin.strip() for origin in os.environ.get("CAM_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    )
    log_format = os.environ.get("CAM_LOG_FORMAT", "text").strip().lower()
    if log_format not in ("text", "json"):
        raise ValueError("CAM_LOG_FORMAT must be 'text' or 'json'")
    log_level = os.environ.get("CAM_LOG_LEVEL", "INFO").strip().upper()
    if log_level not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        raise ValueError("CAM_LOG_LEVEL must be a standard logging level")
    binary_transport = _env_bool("CAM_BINARY_TRANSPORT", True)
    file_roots = tuple(
        part.strip() for part in os.environ.get("CAM_FILE_ACCESS_ROOTS", "").split(os.pathsep)
        if part.strip()
    )
    return Settings(
        data_dir=resolved_data,
        static_dir=resolved_static,
        max_upload_bytes=int(max_upload_mb * 1024 * 1024),
        auth_token=(os.environ.get("CAM_AUTH_TOKEN") or "").strip() or None,
        allowed_origins=origins,
        log_level=log_level,
        log_format=log_format,
        cookie_secure=_env_bool("CAM_COOKIE_SECURE", False),
        job_retention=_env_int("CAM_JOB_RETENTION", 200, minimum=1),
        binary_transport=binary_transport,
        file_access_roots=file_roots,
    )
