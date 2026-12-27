# PyCAM Web

PyCAM Web is a modern web rebuild of the original PyCAM toolpath generator:
a FastAPI backend with a pure-Python CAM engine under `backend/`, and a
React + Tailwind + shadcn/ui + three.js frontend under `frontend/`.

## Features

- 3D viewport for STL/DXF/SVG models, generated toolpaths, G-code backplots and
  heightmap material-removal simulations
- Toolpath generation (slice, contour, surface, engrave), multi-tool programs
  and LinuxCNC / GRBL / Marlin G-code dialects, plus G-code import/backplot
- Heightmap simulation with gouge/leftover verification, machine work-envelope
  checks, persisted simulation results and downloadable HTML/JSON verification
  reports
- Background jobs with progress, cancellation, reload recovery and startup
  reconciliation of interrupted jobs
- Project lifecycle: templates, custom machine/material/process presets and
  custom project templates, YAML flow import/export, duplicate/delete, and
  undo/redo with keyboard shortcuts
- Performance work: model-import caching, spatial-hash STL import, cached and
  gzip-compressed geometry payloads, NumPy heightmap sweep

See [backend/README.md](backend/README.md) and
[frontend/README.md](frontend/README.md) for architecture, API and UI details.

## Development

Backend (Python >= 3.12, [uv](https://docs.astral.sh/uv/)):

```bash
cd backend
uv sync
uv run uvicorn cam.main:app --reload --port 8000
```

Frontend (Node 24+):

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173, proxies /api to http://127.0.0.1:8000
```

If the API runs elsewhere, point the dev proxy at it:
`CAM_API_URL=http://127.0.0.1:8010 npm run dev`.

Tests and checks:

```bash
cd backend && uv run ruff check src tests && uv run pytest -q
cd frontend && npm run lint && npm run test && npm run build
```

## Docker (single image)

`Dockerfile.web` builds a single self-contained image with the FastAPI
backend, the compiled frontend and a persistent `/data` volume, running as a
non-root user with a healthcheck:

```bash
docker build -f Dockerfile.web -t pycam-web .
docker run --rm -p 8000:8000 -v pycam-data:/data pycam-web
```

Or with Compose:

```bash
docker compose up --build
```

Open http://localhost:8000. The `/data` volume stores the SQLite database,
uploaded assets, generated toolpaths, persisted simulations, report files and
the custom preset/template library. Run a single uvicorn worker per data
directory (the default); background jobs are coordinated by the API process.

## Production configuration

The backend validates its environment at startup (see
[backend/README.md](backend/README.md#environment-variables)):

- `CAM_DATA_DIR`, `CAM_STATIC_DIR`, `CAM_MAX_CPUS`
- `CAM_AUTH_TOKEN` — optional single-user token; when set, the UI asks for it
  and the API issues an HttpOnly session cookie. Leave unset for trusted local
  use. `CAM_COOKIE_SECURE=1` marks the cookie Secure behind HTTPS.
- `CAM_MAX_UPLOAD_MB` (default 256), `CAM_JOB_RETENTION` (default 200)
- `CAM_ALLOWED_ORIGINS` (comma-separated CORS allowlist, empty = same-origin)
- `CAM_FILE_ACCESS_ROOTS` (optional `:`-separated allowlist for local `file`
  model sources; unset keeps legacy unrestricted local paths)
- `CAM_BINARY_TRANSPORT=0` — disable binary viewer transport and use JSON
- `CAM_LOG_LEVEL`, `CAM_LOG_FORMAT=json`
- `CAM_GEOMETRY_CACHE_MB`, `CAM_GEOMETRY_GZIP`, `CAM_GEOMETRY_GZIP_MIN_BYTES`

Run a single API process per data directory; a startup lock rejects a second
process using the same directory. Readiness is exposed at `/api/ready` and
liveness at `/api/health`.

Backup the database and data files:

```bash
cd backend
uv run python -m cam.backup --data-dir ../data --output ../backups
```

Container verification (CI runs the same script):

```bash
docker build --network=host -f Dockerfile.web -t pycam-web .
docker run -d --name pycam-smoke -p 8000:8000 -v pycam-data:/data pycam-web
python3 scripts/docker_smoke.py --base-url http://127.0.0.1:8000 \
  --container pycam-smoke --image pycam-web
```

The smoke script checks the non-root user, healthcheck, UI/library endpoints,
a real generate → simulate → verification-report workflow, binary simulation
transport and restart persistence.

## End-to-end tests

Playwright specs live under `frontend/e2e` and run against the built frontend
served by a temporary backend instance:

```bash
cd backend && uv sync --frozen
cd frontend && npm install && npm run build && npx playwright install chromium
npm run test:e2e
```

## Examples

The `examples/` directory contains sample models and a working YAML flow:

- **STL models**: `Box0.stl`, `Box0+1.stl`, `Box1.stl`, `Box2.stl`, `Box3.stl`,
  `Sphere0.stl`, `Sphere_cut.stl`, `SampleScene.stl`, `SampleScene2.stl`,
  `SampleScene3.stl`, `sled.stl`, `pycam.stl`, `pycam-textbox.stl`,
  `TestModel.stl` and `problem_1_triangle.stl`
- **2D models**: `rectangle.svg`, `polygons.svg`, `polygon2.svg`–`polygon5.svg`,
  `multilayer_engrave.svg`, `pycam_text_2d.svg`, `simple-shapes.dxf` and
  `pycam-text.dxf`
- **OpenSCAD sources**: `pycam-textbox.scad`, `SampleScene2.scad`,
  `SampleScene3.scad` and `Sphere_cut.scad`
- **YAML flow**: `examples/yaml_flow_working.yml` — import it with the UI's
  **Import YAML flow** action; relative model paths resolve against the
  repository root, so its `examples/Box0.stl` reference works from either the
  repository root or `backend/`

Upload models with the sidebar's **Import model file** button. The frontend
README documents all implemented panels and shortcuts.

## Keyboard shortcuts

- `Ctrl/Cmd+Z` — undo, `Ctrl/Cmd+Shift+Z` or `Ctrl+Y` — redo
- `Ctrl/Cmd+S` — save project
- `?` — keyboard shortcut help (also available from the top bar)

## Layout

- `backend/` — FastAPI API, Pydantic project schema, CAM engine, SQLite storage,
  background jobs, reports and tests
- `frontend/` — Vite + React + TypeScript UI (zustand store, three.js viewport,
  shadcn/ui components)
- `examples/` — sample models, OpenSCAD sources and a working YAML flow
- `Dockerfile.web`, `docker-compose.yml` — single-image production deployment

## License & credits

PyCAM Web is licensed under GPL-3.0-or-later (see `LICENSE.TXT` and
`COPYING.TXT`). It is based on the original PyCAM toolpath generator created by
Lode Leroy, with later contributions from Lars Kruse and other PyCAM
contributors.
