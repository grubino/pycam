"""FastAPI application factory for the PyCAM web service."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from cam import __version__
from cam.api import (assets, exports, jobs, library, models, projects, reports, simulations,
                     timeline, toolpaths)
from cam.engine.cutters import CylindricalCutter, SphericalCutter, ToroidalCutter
from cam.engine.importers import SUPPORTED_EXTENSIONS
from cam.jobs import JobManager
from cam.storage import Store


# Cutter shapes exposed to the UI (maps the legacy PyCAM tool shapes to engine classes)
CUTTER_SHAPES = {
    "flat_bottom": CylindricalCutter.__name__,
    "ball_nose": SphericalCutter.__name__,
    "torus": ToroidalCutter.__name__,
}


def _default_data_dir() -> Path:
    """Data directory for the database, assets, generated toolpaths and exports."""
    configured = os.environ.get("CAM_DATA_DIR")
    if configured:
        return Path(configured)
    # default when running from a repo checkout: <repo>/data
    return Path(__file__).resolve().parents[4] / "data"


def _get_static_dir() -> Path:
    """Directory containing the built frontend (override via CAM_STATIC_DIR)."""
    configured = os.environ.get("CAM_STATIC_DIR")
    if configured:
        return Path(configured)
    # default when running from a repo checkout: <repo>/frontend/dist
    return Path(__file__).resolve().parents[4] / "frontend" / "dist"


def create_app(store: Store | None = None, data_dir: str | Path | None = None) -> FastAPI:
    if store is None:
        base_dir = Path(data_dir) if data_dir is not None else _default_data_dir()
        base_dir.mkdir(parents=True, exist_ok=True)
        store = Store(base_dir / "cam.db", base_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.jobs.shutdown()

    app = FastAPI(
        title="PyCAM Web",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.store = store
    store.reconcile_orphaned_jobs()
    store.prune_jobs()
    app.state.jobs = JobManager(store)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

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
    static_dir = _get_static_dir()
    if static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")

    return app
