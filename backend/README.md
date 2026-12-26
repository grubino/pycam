# PyCAM Web — Backend

FastAPI backend + pure-Python CAM engine for the PyCAM web rebuild.

## Layout

- `src/cam/engine/` — pure computational CAM engine ported from legacy PyCAM (`pycam/`),
  with all GTK/OpenGL/event-bus coupling removed:
  - `geometry/` — points, lines, planes, triangles, polygons, `PolygonExtractor`,
    kd-trees, matrices, intersections, models (`Model`, `ContourModel`)
  - `cutters/` — cylindrical, spherical, toroidal cutter collision math
  - `toolpath/` — `Toolpath`/`Bounds`/steps/filters, motion grids (`MotionGrid`),
    support bridges (`SupportGrid`)
  - `generators/` — DropCutter (surface), PushCutter (slice + contour/waterline),
    ContourFollow, EngraveCutter
  - `processors/` — scanline → polygon processing (`ContourCutter`, `PolygonCutter`)
  - `importers/` — STL (ascii/binary), DXF, SVG (direct)
  - `exporters/` — GCode (`LinuxCNC` dialect), STL, SVG
  - helpers: `parallel.py`, `progress.py`, `locations.py`, `units.py`, `iterators.py`, `log.py`
- `src/cam/domain.py` — Pydantic project schema with collections `models`, `tools`,
  `materials`, `machines`, `processes`, `bounds`, `stock`, `tasks`, `toolpaths`,
  `export_settings`, `exports` (compatible with the legacy YAML flow format)
- `src/cam/executor.py` — execution: model resolution/transformations, bounds,
  stock boxes, motion grids, toolpath generation, toolpath transformations
  (clone/shift/crop), GCode/STL export, toolpath serialization
- `src/cam/library.py` — built-in machine/material presets and the feeds & speeds
  advisor (surface speed → rpm, chip load × flutes → feed, machine-limit clamping)
- `src/cam/simulation.py` — heightmap material-removal simulation for flat, ball
  and toroidal cutters, volume statistics, verification against design models
  (gouge / leftover vs tolerance) and machine work-envelope checks
- `src/cam/storage.py` — SQLite store (`projects`, `assets`, `jobs`, `toolpaths`)
  plus a data directory for uploaded files, generated toolpaths and exports
- `src/cam/jobs.py` — job execution in spawned worker processes (or inline when
  `CAM_SYNC_JOBS=1`)
- `src/cam/api/` — FastAPI routers (`assets`, `projects`, `toolpaths`, `exports`,
  `jobs`, `models`, `library`, `simulations`)
- `src/cam/main.py` — ASGI entrypoint (`uvicorn cam.main:app`)
- `tests/` — pytest suite: ported legacy tests, golden-parity tests against legacy
  PyCAM output, and API workflow tests

## API overview

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | service status + version |
| GET | `/api/engine/info` | cutter shapes, strategies, importers, exporters |
| POST | `/api/assets` | upload STL/DXF/SVG (multipart `file`) → metadata + bounds |
| GET | `/api/assets/{id}` / `/api/assets` | asset metadata |
| GET | `/api/assets/{id}/geometry` | triangles / polygons for the 3D viewer |
| DELETE | `/api/assets/{id}` | delete asset |
| GET/POST | `/api/projects` | list / create project (name + document) |
| GET/PUT/DELETE | `/api/projects/{id}` | read / replace document (bumps revision) / delete |
| POST | `/api/projects/import-yaml` | import legacy PyCAM YAML flow file |
| GET | `/api/library` | built-in machine/material presets + operation kinds |
| GET | `/api/projects/{id}/models/{name}/geometry` | resolved + transformed model geometry for the 3D viewer |
| POST | `/api/projects/{id}/advisor` | feeds & speeds advisor (tool/material/machine/operation) |
| POST | `/api/projects/{id}/simulate` | heightmap material-removal simulation + verification |
| POST | `/api/projects/{id}/tasks/{task}/generate` | generate toolpath from a task (`?result_name=`) |
| POST | `/api/projects/{id}/toolpaths/{name}/generate` | generate a named toolpath definition |
| GET | `/api/projects/{id}/toolpaths` | list generated toolpaths |
| GET/DELETE | `/api/projects/{id}/toolpaths/{name}/result` | stored moves + stats |
| POST | `/api/projects/{id}/exports/{name}/run` | run an export definition (GCode/STL) |
| GET | `/api/projects/{id}/exports/{name}/download` | download generated export file |
| GET | `/api/jobs` / `/api/jobs/{id}` | job status (`queued`/`running`/`completed`/`failed`/`cancelled`) |
| DELETE | `/api/jobs/{id}` | cancel a running job |
| WS | `/api/jobs/{id}/events` | live job progress stream |

The project document (see `cam/domain.py`) contains the named collections
`models`, `tools`, `materials`, `machines`, `processes`, `bounds`, `stock`,
`tasks`, `toolpaths`, `export_settings` and `exports`. Model sources can
reference uploaded assets (`{"type": "asset", "asset_id": "..."}`), local files
(`{"type": "file", "location": "..."}`), other models (`copy`, `model`,
`support_bridges`). Toolpath definitions reference tasks and support `clone` /
`shift` / `crop` transformations (clone offsets accept percentages like
`"110%"`).

## Machines, materials, stock, advisor and simulation

- `machines` — work area + origin, spindle speed range and maximum feed rate,
  post processor dialect and units. Tasks may reference a machine; simulations
  include a work-envelope verification (`fits` / violation list).
- `materials` — surface speed (m/min) and chip-load factor (mm/tooth per mm of
  tool diameter). Built-in presets are served by `GET /api/library` and can be
  copied into a project from the UI.
- `stock` — workpiece definition: material reference plus a box specified as
  margins around models (default) or absolute lower/upper coordinates.
- **Feeds & speeds advisor** (`POST /api/projects/{id}/advisor`) computes
  spindle speed `n = 1000 * vc / (pi * D)`, chip load
  `fz = chipload_factor * D * operation_factor`, feed `vf = n * flutes * fz`,
  plunge feed (`0.4 * vf`) and a step-down suggestion, clamped to the selected
  machine's spindle/feed limits with warnings. Operations: `roughing`,
  `finishing`, `engraving`.
- **Simulation** (`POST /api/projects/{id}/simulate`) replays the stored
  toolpath on a heightmap grid over the stock XY extent (adaptive resolution
  bounded by a work budget, flat/ball/toroidal cutter profiles). It reports
  removed volume/percent and verifies the remaining surface against
  upward-facing model triangles (gouge and leftover maxima vs tolerance,
  default 0.5 mm) and the machine envelope.

## Environment variables

- `CAM_DATA_DIR` — data directory (default: `<repo>/data`)
- `CAM_STATIC_DIR` — directory with the built frontend to serve at `/` (default: `<repo>/frontend/dist`)
- `CAM_MAX_CPUS` — limit engine parallelism (`1` = serial execution)
- `CAM_SYNC_JOBS=1` — run jobs inline instead of spawning worker processes (used by tests)

## Development

```bash
cd backend
uv sync                 # create venv and install deps (incl. dev group)
uv run pytest           # run tests
uv run ruff check src tests
uv run uvicorn cam.main:app --reload --port 8000
```

Requirements: Python >= 3.12, [uv](https://docs.astral.sh/uv/).

## License

GPL-3.0-or-later (inherited from PyCAM).
