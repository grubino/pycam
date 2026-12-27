"""FastAPI application factory for the PyCAM web service."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from cam import __version__
from cam.api import (assets, auth, exports, jobs, library, models, projects, reports,
                     simulations, timeline, toolpaths)
from cam.api.middleware import install_middleware
from cam.config import load_settings
from cam.engine.cutters import CylindricalCutter, SphericalCutter, ToroidalCutter
from cam.engine.importers import SUPPORTED_EXTENSIONS
from cam.jobs import JobManager
from cam.locking import acquire_data_dir_lock, release_data_dir_lock
from cam.storage import Store


# Cutter shapes exposed to the UI (maps the legacy PyCAM tool shapes to engine classes)
CUTTER_SHAPES = {
    "flat_bottom": CylindricalCutter.__name__,
    "ball_nose": SphericalCutter.__name__,
    "torus": ToroidalCutter.__name__,
}


def create_app(store: Store | None = None, data_dir: str | Path | None = None) -> FastAPI:
    settings = load_settings(data_dir=data_dir)
    if store is None:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        data_lock = acquire_data_dir_lock(settings.data_dir)
        store = Store(settings.data_dir / "cam.db", settings.data_dir)
    else:
        settings = load_settings(data_dir=store.data_dir)
        data_lock = None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            app.state.jobs.shutdown()
            release_data_dir_lock(app.state.data_lock)

    app = FastAPI(
        title="PyCAM Web",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.store = store
    app.state.data_lock = data_lock
    install_middleware(app, settings)
    store.reconcile_orphaned_jobs()
    store.prune_jobs(settings.job_retention)
    app.state.jobs = JobManager(store)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/api/ready")
    def ready():
        checks = {"database": False, "data_dir": False}
        try:
            with store._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            checks["database"] = True
        except Exception:  # noqa: BLE001 - readiness probe reports failure
            pass
        try:
            settings.data_dir.mkdir(parents=True, exist_ok=True)
            probe = settings.data_dir / ".ready-probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            checks["data_dir"] = True
        except Exception:  # noqa: BLE001
            pass
        ready_status = all(checks.values())
        return JSONResponse(
            status_code=200 if ready_status else 503,
            content={"status": "ready" if ready_status else "degraded", "checks": checks})

    @app.get("/api/engine/info")
    def engine_info() -> dict:
        return {
            "version": __version__,
            "cutter_shapes": sorted(CUTTER_SHAPES.keys()),
            "cutter_classes": CUTTER_SHAPES,
            "strategies": ["slice", "contour", "surface", "engrave"],
            "importers": list(SUPPORTED_EXTENSIONS),
            "exporters": ["gcode:linuxcnc", "model:stl"],
        }

    app.include_router(auth.router)
    app.include_router(assets.router)
    app.include_router(projects.router)
    app.include_router(models.router)
    app.include_router(library.router)
    app.include_router(simulations.router)
    app.include_router(reports.router)
    app.include_router(timeline.router)
    app.include_router(toolpaths.router)
    app.include_router(exports.router)
    app.include_router(jobs.router)

    # serve the built frontend (single-image deployment or local production preview)
    static_dir = settings.static_dir
    if static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")

    return app
