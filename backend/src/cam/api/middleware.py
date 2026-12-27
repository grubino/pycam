"""HTTP middleware: auth gate, upload limit, security headers, request logging."""

from __future__ import annotations

import json
import logging
import time
import uuid

from fastapi import Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from cam.api.auth import is_authenticated

_log = logging.getLogger("cam.http")

PUBLIC_PREFIXES = (
    "/api/health",
    "/api/ready",
    "/api/auth/status",
    "/api/auth/session",
)


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "method", "path", "status", "duration_ms"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(settings):
    logger = logging.getLogger("cam")
    logger.setLevel(getattr(logging, settings.log_level, logging.INFO))
    if settings.log_format == "json":
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.handlers[:] = [handler]
        logger.propagate = False


def _is_public(path):
    return any(path == prefix or path.startswith(prefix + "/")
               for prefix in PUBLIC_PREFIXES) or not path.startswith("/api/")


def install_middleware(app, settings):
    configure_logging(settings)
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.allowed_origins),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def request_middleware(request: Request, call_next):
        started = time.perf_counter()
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        path = request.url.path
        if request.method in ("POST", "PUT", "PATCH"):
            raw_length = request.headers.get("content-length")
            if raw_length:
                try:
                    length = int(raw_length)
                except ValueError:
                    length = 0
                if length > settings.max_upload_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request body exceeds the configured upload limit"},
                        headers={"X-Request-ID": request_id})
        if path.startswith("/api/") and not _is_public(path):
            if not is_authenticated(request.cookies, settings):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Authentication required"},
                    headers={"X-Request-ID": request_id,
                             "WWW-Authenticate": "Bearer"})
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
        if path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        duration_ms = round((time.perf_counter() - started) * 1000.0, 1)
        _log.info(
            "%s %s -> %s (%.1f ms)", request.method, path, response.status_code,
            duration_ms,
            extra={"request_id": request_id, "method": request.method, "path": path,
                   "status": response.status_code, "duration_ms": duration_ms})
        return response



