# PyCAM Web — Backend

FastAPI backend + pure-Python CAM engine for the PyCAM web rebuild.

## Layout

- `src/cam/engine/` — pure computational CAM engine ported from original PyCAM,
  with all GTK/OpenGL/event-bus coupling removed:
  - `geometry/` — points, lines, planes, triangles, polygons, `PolygonExtractor`,
    kd-trees, matrices, intersections, models (`Model`, `ContourModel`)
  - `cutters/` — cylindrical, spherical, toroidal cutter collision math
  - `toolpath/` — `Toolpath`/`Bounds`/steps/filters, motion grids (`MotionGrid`),
    support bridges (`SupportGrid`)
  - `generators/` — DropCutter (surface), PushCutter (slice + contour/waterline),
    EngraveCutter
  - `processors/` — scanline → polygon processing (`ContourCutter`)
  - `importers/` — STL (ascii/binary), DXF, SVG (direct)
  - `exporters/` — GCode (`LinuxCNC`, `GRBL`, `Marlin` dialects) and STL
  - helpers: `parallel.py`, `progress.py`, `locations.py`, `units.py`, `iterators.py`, `log.py`
- `src/cam/domain.py` — Pydantic project schema with collections `models`, `tools`,
  `materials`, `machines`, `processes`, `bounds`, `stock`, `tasks`, `toolpaths`,
  `programs`, `export_settings`, `exports` (compatible with the legacy YAML flow
  format)
- `src/cam/executor.py` — execution: model resolution/transformations, bounds,
  stock boxes, motion grids, toolpath generation, toolpath transformations
  (clone/shift/crop), GCode/STL export, toolpath serialization
- `src/cam/model_cache.py` — fingerprint-keyed in-memory cache for imported
  models (path + mtime + size, LRU bounded, duplicate-import protection)
- `src/cam/heightmap.py` — NumPy-vectorized heightmap sweep with analytic fast
  paths for constant-z and sloped flat-cutter moves
- `src/cam/library.py` — built-in machine/material/process presets, project
  templates, slug helpers, custom library merging and the feeds & speeds advisor
  (surface speed → rpm, chip load × flutes → feed, machine-limit clamping)
- `src/cam/reports.py` — verification report builder and HTML/JSON renderers
- `src/cam/simulation.py` — heightmap material-removal simulation for flat, ball
  and toroidal cutters, volume statistics, verification against design models
  (gouge / leftover vs tolerance) and machine work-envelope checks
- `src/cam/gcode.py` — G-code import parser and backplot builder (G0/G1/G2/G3
  modal motion, XY arcs with I/J or R, units, incremental mode, dwells, tools,
  comments/checksums, warnings) emitting viewer/timeline moves and statistics
- `src/cam/storage.py` — SQLite store (`projects`, `assets`, `jobs`, `toolpaths`,
  `simulations`, `library_items`, `schema_migrations`) plus a data directory for
  uploaded files, generated toolpaths, simulations, exports and reports;
  includes consistent SQLite + file backups (`Store.backup_to` / `cam.backup`)
- `src/cam/binary_transport.py` — versioned `PCBM` typed-array container and
  encoders for geometry (trimesh/polygon), toolpaths, backplots and simulation
  heights (content negotiation via `Accept: application/vnd.pycam.binary`)
- `src/cam/config.py` — validated environment settings
- `src/cam/locking.py` — single-writer data-directory lock
- `src/cam/api/middleware.py` — optional auth gate, upload limits, security
  headers, request IDs, structured request logging and optional CORS
- `src/cam/api/auth.py` — optional `CAM_AUTH_TOKEN` session-cookie login
- `src/cam/backup.py` — CLI backup (`python -m cam.backup`)
- `src/cam/jobs.py` — job execution in spawned worker processes (or inline when
  `CAM_SYNC_JOBS=1`)
- `src/cam/api/` — FastAPI routers (`assets`, `projects`, `toolpaths`, `exports`,
  `jobs`, `models`, `library`, `simulations`, `reports`, `timeline`)
- `src/cam/main.py` — ASGI entrypoint (`uvicorn cam.main:app`)
- `tests/` — pytest suite: ported legacy tests, golden-parity tests against legacy
  PyCAM output, and API workflow tests

## API overview

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` / `/api/ready` | liveness status / database + data-dir readiness |
| GET/POST/DELETE | `/api/auth/status`, `/api/auth/session` | optional token login/session status/logout |
| GET | `/api/engine/info` | cutter shapes, strategies, importers, exporters |
| POST | `/api/assets` | upload STL/DXF/SVG models or G-code (NC/NGC/GCODE/TAP) → metadata + bounds |
| GET | `/api/assets/{id}` / `/api/assets` | asset metadata |
| GET | `/api/assets/{id}/geometry` | triangles / polygons for the 3D viewer (cached + gzip) |
| GET | `/api/assets/{id}/backplot` | G-code backplot (moves, stats, summary, kinematics timeline) |
| DELETE | `/api/assets/{id}` | delete asset |
| GET | `/api/library` | built-in + custom machines/materials/processes/templates, operations |
| POST/DELETE | `/api/library/{machines,materials,processes,templates}` | save/delete custom presets and project templates |
| GET/POST | `/api/library/export`, `/api/library/import` | portable custom library JSON export/import (`skip`/`replace`/`rename`) |
| GET/POST | `/api/projects` | list / create project (name + document, or built-in/custom `template`) |
| GET | `/api/projects/{id}/export-yaml` | export project document as legacy-compatible YAML flow |
| GET/PUT/DELETE | `/api/projects/{id}` | read / replace document (bumps revision) / delete |
| POST | `/api/projects/import-yaml` | import legacy PyCAM YAML flow file |
| GET | `/api/library` | built-in machine/material presets, project templates + operation kinds |
| GET | `/api/projects/{id}/models/{name}/geometry` | resolved + transformed model geometry for the 3D viewer (cached + gzip) |
| POST | `/api/projects/{id}/advisor` | feeds & speeds advisor (tool/material/machine/operation) |
| POST | `/api/projects/{id}/simulate` | heightmap simulation + verification (sync result; `?async=true` → job) |
| GET | `/api/projects/{id}/toolpaths/{name}/simulation` | persisted valid simulation result (or `204`) |
| POST | `/api/projects/{id}/reports/verification` | verification report (`?format=html` or `json`; `?async=true` → job) |
| GET | `/api/projects/{id}/reports/{report_id}/download` | download report generated by a completed report job |
| POST | `/api/projects/{id}/timeline` | kinematics timeline for a generated toolpath (machine rapid/accel/tool change) |
| POST | `/api/projects/{id}/timeline/compare` | compare toolpath timing + work-envelope fit across machines |
| POST | `/api/projects/{id}/programs/{name}/timeline` | combined kinematics timeline for a multi-tool program (tool changes + tools map) |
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
  rapid feed, acceleration (optional; `null` = constant-speed timing) and tool
  change time, post processor dialect and units. Tasks may reference a machine;
  simulations include a work-envelope verification (`fits` / violation list).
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
- **Kinematics timeline** (`POST /api/projects/{id}/timeline`) replays the
  stored basic moves using the machine's `rapid_feed`, `acceleration` and
  `tool_change_time`. Cutting moves use the active feedrate, safety markers
  become rapid hops (to `safety_height` or a derived height matching the
  viewer backplot), `select_tool` adds tool-change time and `delay` adds dwell.
  With `acceleration` set, a look-ahead trapezoidal planner is used (junction
  speed limited by `min(v_prev, v_next) * max(0, cos angle)`). The result
  contains segment timings (`cut`/`rapid`/`dwell`/`tool_change`), duration
  totals and the tool shape for playback markers.
- **Machine comparison** (`POST /api/projects/{id}/timeline/compare`) returns
  timing summaries (total/cutting/rapid/dwell/tool-change seconds, tool
  changes, distance) plus work-envelope fit/violations for each machine.

## Verification reports

`POST /api/projects/{id}/reports/verification?format=html|json` accepts the same
body as `/simulate` (`toolpath`, `stock`, `resolution`, `tolerance`, `models`,
`machine`) and returns a downloadable report (`Content-Disposition` attachment,
filename `<project>_<toolpath>_verification.html|json`). The report runs a fresh
simulation and contains:

- project/toolpath identity and revision, generated timestamp and app version
- job setup: tool (shape, dimensions, flutes, feed, spindle), process, machine,
  material and stock box
- simulation grid/parameters and volume statistics (heightmap omitted)
- surface verification: tolerance, samples, gouge/leftover counts and maxima,
  verified/skipped models, outside-stock samples
- machine work-envelope fit and violations (or `machine_fits: null` when no
  machine is assigned)
- kinematics timing summary (total/cutting/rapid/dwell/tool-change seconds,
  distance, moves, safety height) and stored toolpath statistics

The JSON format is the structured report itself; the HTML format is a
self-contained printable page with PASS / REVIEW REQUIRED verdicts and warnings
(gouge/leftover, skipped 2D models, outside-stock samples, envelope violations).
`summary.passed` requires both surface verification and (when a machine is
assigned) work-envelope fit.

## Custom presets and project templates

`GET /api/library` returns built-in presets merged with custom items persisted
in the SQLite `library_items` table, plus a `custom` map listing the custom ids
per collection (`machines`, `materials`, `processes`, `templates`):

- `POST /api/library/machines` — `{name, data}` validated as `MachineDef`
- `POST /api/library/materials` — `{name, data}` validated as `MaterialDef`
- `POST /api/library/processes` — `{name, data}` validated as `ProcessDef`
  (built-in process presets include `roughing_zigzag`, `roughing_spiral`,
  `finishing_slice`, `surfacing`, `engraving`)
- `POST /api/library/templates` — `{name, description?, notes?, doc}` validated
  as `ProjectDoc`; custom templates appear in `/api/library` `templates` and can
  be used via `POST /api/projects {"template": "<custom_id>"}`
- `DELETE /api/library/{machines|materials|processes|templates}/{id}` — delete
  a custom item (built-ins cannot be deleted; returns 404)

Custom ids are lowercase slugs of the provided name (e.g. `Shop Router` →
`shop_router`). Names/ids colliding with built-ins or existing custom items are
rejected with `409`, empty/too-long names with `400`, and invalid preset data
with `422`. Custom library items are global to the data directory, persist
across restarts and are independent of individual projects.

## Project templates

`GET /api/library` includes `templates` — built-in starter project documents:
`aluminum_rough_finish` (two-tool desktop router job + LinuxCNC program),
`wood_profile_grbl` (hardwood + GRBL `.nc` export) and `steel_facing` (bench
mill surface facing). `POST /api/projects` accepts `{"name": ..., "template":
"<id>"}` to create a project from a template (providing both `template` and
`doc` is rejected; unknown templates return 404). Templates configure machines,
materials, tools, processes, bounds, stock, tasks, toolpaths, programs, export
settings and exports; model-dependent references are left empty and bounds/stock
fall back to all project models. The frontend binds empty task `collision_models`
to the first imported model automatically.

## Simulation persistence and verification report jobs

- **Persisted simulations** (`simulations` table + JSON files under
  `projects/<id>/simulations/`, written atomically) store the latest heightmap
  result for each project/toolpath together with its request parameters and a
  signature. The signature hashes the project revision, recursive workspace
  model fingerprints (asset/file paths + mtimes/sizes + model definitions),
  a digest of the stored toolpath payload, and the simulation parameters.
  - `GET /api/projects/{id}/toolpaths/{name}/simulation` returns the stored
    result while the signature still matches, otherwise `204 No Content`.
    Stored simulations are invalidated when the project/stock/model/tool
    definitions, source files or toolpath result change, and are removed when
    the toolpath is regenerated or the project is deleted.
  - `POST .../simulate` (sync) and the `simulate_toolpath` job reuse a valid
    stored simulation automatically; changed inputs compute and persist a new
    result.
- **Background simulation/report jobs**:
  - `POST /api/projects/{id}/simulate?async=true` returns `202` with a
    `simulate_toolpath` job (progress phases from simulation + verification).
  - `POST /api/projects/{id}/reports/verification?format=html|json&async=true`
    returns a `verification_report` job. It reuses a valid stored simulation
    when the request parameters match (otherwise computes and persists one),
    maps simulation progress to 0–80% and report building/saving to 80–100%,
    and writes the rendered report under `projects/<id>/reports/` (atomic write).
    The job result carries `report_id`, `filename`, `format`, `size` and
    `reused_simulation`; the report is downloadable from
    `GET /api/projects/{id}/reports/{report_id}/download`.
  - Without `?async=true`, the existing synchronous `/simulate` and
    `/reports/verification` API behavior remains available for tools/tests (and
    also reuses/persists simulations).
  - Cancelled simulation/report jobs check job status before persisting results
    or report files, so cancellation leaves no new stored artifacts.
- **Project lifecycle**: `GET /api/projects/{id}/export-yaml` serializes the
  normalized project document as a legacy-compatible YAML flow (round-trips
  with `/api/projects/import-yaml`). Deleting a project also removes its
  toolpaths, simulations, reports, job records and project files.

## Background jobs and cancellation

Toolpath/task generation, exports, simulations and verification reports run in
spawned worker processes (unless `CAM_SYNC_JOBS=1`). `DELETE /api/jobs/{id}`
cancels a queued or running job: the job is marked `cancelled`, the worker
receives `SIGTERM` (with a `kill` fallback), and the worker's cleanup terminates
any nested process pool. Late worker progress/completion/failure updates only
apply while a job is active, and workers check job state before storing
toolpaths, exports, simulations or reports, so cancelled jobs leave no stored
artifacts.

On application startup, orphaned `queued`/`running` jobs left by a previous
server process (for example during a `--reload` restart) are reconciled to
`failed` with message `Interrupted` and an explanatory error, so stale jobs no
longer appear to run forever. Terminal job history is pruned to the newest 200
records on startup.

## G-code import and backplot

- **Uploads** with `.nc`, `.ngc`, `.gcode`, `.gco`, `.tap` or `.cnc`
  extensions are stored as assets of kind `gcode`; the parsed summary
  (line/move/rapid/cut/arc counts, tools, feedrates, bounds, warnings,
  estimated duration) is kept in the asset metadata.
- **Parser** (`src/cam/gcode.py`) supports modal `G0`/`G1`/`G2`/`G3` motion,
  XY-plane arcs (`I`/`J` offsets or `R` radius, including full circles,
  flattened within 0.05 mm tolerance), `G20`/`G21` units (normalized to mm),
  `G90`/`G91` positioning, `F` feedrates, `G4` dwells, tool changes
  (`T`/`M6`, `M0` pauses and `(tool change: Tn)` comments), `;`/`(...)`
  comments, line numbers and checksums. Unsupported commands are skipped and
  reported in `summary.warnings` (setup codes such as `G92`/`G28` do not
  trigger modal motion).
- **Backplot payload** (`GET /api/assets/{id}/backplot`) returns
  `{asset_id, filename, moves, stats, summary, timeline}`: the serialized
  moves are compatible with the 3D viewer, and `timeline` is built with the
  shared kinematics timeline module (default rapid feed / parsed feeds and
  dwells) for playback.

## Performance and caching

- **STL vertex deduplication** uses a spatial hash (`PointKdtree`) with the
  same nearest-point semantics as the legacy kd-tree (squared distance strictly
  below `tolerance`, strict `<`). Importing a 125k-triangle binary STL dropped
  from ~54 s to ~3.4 s while preserving legacy orientation/normal handling and
  degenerate-triangle warning behaviour.
- **Model import cache** (`cam/model_cache.py`) keys parsed models by local file
  path, `mtime_ns` and size. Upload, execution (`resolve_model`), simulation and
  asset geometry reuse cached read-only models; transformations copy before
  modifying. Eviction is LRU (max 8 entries / 600k items), and concurrent
  identical loads are serialized per fingerprint. File changes are picked up
  automatically through the fingerprint.
- **Geometry response cache** (`cam/api/geometry.py`) stores compact JSON bytes
  for asset geometry and transformed project-model geometry. Project-model keys
  include the serialized model definition plus recursive source/asset
  fingerprints, so transformation edits, asset changes and asset deletion
  invalidate entries (never serving stale geometry). Gzip responses are cached
  separately and served when the client accepts `gzip` (respecting `q=0`);
  a 125k-triangle model shrinks from ~22 MB JSON to ~1.8 MB compressed. Cache
  size defaults to 64 MB (`CAM_GEOMETRY_CACHE_MB`), with per-key locking against
  duplicate concurrent builds.
- **Heightmap simulation** (`cam/heightmap.py`, `cam/simulation.py`) uses
  NumPy grid-window evaluation: exact analytic fast paths for constant-z moves
  (all cutter shapes: nearest sample is exact for monotonic cutter profiles)
  and sloped flat-cutter moves (extreme eligible sample interval), with batched
  vectorized stamps for sloped ball/torus moves. A 180×180 grid benchmark
  dropped from ~1.24 s to ~0.009 s with bit-identical heights versus the scalar
  reference. Surface verification samples upward triangles in bulk and caches
  the sample arrays on resolved models.
- **Upload handling** runs CPU-bound STL/G-code import in the threadpool so the
  event loop stays responsive during large imports.
- Measured on the 125k-triangle benchmark: upload ~3.6 s, first asset geometry
  ~1.2–1.5 s (~22 MB raw / ~1.8 MB gzip), repeated geometry ~35 ms including
  client decompression. Transformed model geometry is built once per
  transformation fingerprint and cached afterwards.

## Post-processors and multi-tool programs

- **GCode dialects** (selected by export format `dialect`, and by machine
  `dialect` for defaults):
  - LinuxCNC (`.ngc`) — existing dialect; automatic tool changes via `T<n> M6`.
  - GRBL (`.nc`) — `G17`/`G90`/`G94` header, `(comment)` comments, `F`/`S`
    words, `G4 P<seconds>` dwells, manual tool changes via a comment plus
    `M0` pause, no LinuxCNC-only commands.
  - Marlin (`.gcode`) — `G90` header, `;` comments, feedrates embedded on the
    following move, `G4 S<seconds>` dwells, manual tool changes via `M0`.
- **Programs** (`programs` collection, `ProgramDef`) are ordered lists of
  toolpath definitions with an optional comment. An export with source type
  `program` concatenates the toolpaths into one program; each toolpath's tool
  selection emits the dialect's tool change. Downloads use the dialect file
  extension.
- **Program timeline** (`POST /api/projects/{id}/programs/{name}/timeline`)
  resolves all program toolpaths, inserts safety hops between items, and
  returns the combined kinematics timeline (tool changes counted, `tools` map
  with every tool's shape for playback markers).

## Hardening, binary transport and job history

- **Binary viewer transport**: geometry, toolpath result, G-code backplot and
  stored simulation endpoints return a compact versioned typed-array container
  (`PCBM`) when the client sends `Accept: application/vnd.pycam.binary`.
  Metadata (bounds, stats, verification, timeline, etc.) stays JSON inside the
  container; numeric buffers are little-endian `f32`/`u32`/`u8`. JSON remains
  the default for API clients/tests; `CAM_BINARY_TRANSPORT=0` disables binary
  responses. Geometry responses also support `ETag`/`If-None-Match` (304) and
  gzip compression, with binary and JSON caches sharing the geometry cache.
- **Optional auth**: setting `CAM_AUTH_TOKEN` protects all `/api/*` routes
  except health/ready/auth endpoints. `POST /api/auth/session {"token": ...}`
  sets an HttpOnly SameSite=Strict `pycam_session` cookie; WebSocket job events
  require the same session. Responses include `X-Content-Type-Options`,
  `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`,
  `Content-Security-Policy: frame-ancestors 'none'`, `Cache-Control: no-store`
  on API routes and `X-Request-ID`. Optional CORS allowlist via
  `CAM_ALLOWED_ORIGINS`.
- **Upload limits**: `CAM_MAX_UPLOAD_MB` (default 256) is enforced via
  Content-Length middleware and streaming upload reads (HTTP 413).
- **Data safety**: API startup acquires a data-directory `.lock` (second API
  process fails fast); SQLite `schema_migrations` tracks the baseline schema
  with pre-migration `.bak` backups for unversioned databases;
  `Store.backup_to` / `python -m cam.backup` creates a consistent DB + files
  backup. Job pruning/clear removes associated report files.
- **Jobs API**: `GET /api/jobs?project_id=&limit=&offset=` paginates job
  history; `POST /api/jobs/clear?project_id=` removes terminal jobs (and their
  report files) for the UI history panel.
- **Library portability**: `GET /api/library/export` returns custom items;
  `POST /api/library/import` validates items and handles conflicts with
  `skip` (default), `replace` or `rename`.

## Environment variables

- `CAM_DATA_DIR` — data directory (default: `<repo>/data`)
- `CAM_STATIC_DIR` — directory with the built frontend to serve at `/` (default: `<repo>/frontend/dist`)
- `CAM_MAX_CPUS` — limit engine parallelism (`1` = serial execution)
- `CAM_SYNC_JOBS=1` — run jobs inline instead of spawning worker processes (used by tests)
- `CAM_GEOMETRY_CACHE_MB` — geometry response cache budget in MB (default `64`)
- `CAM_GEOMETRY_GZIP=0` — disable gzip-compressed geometry responses (default on)
- `CAM_BINARY_TRANSPORT=0` — disable binary typed-array viewer responses
- `CAM_MAX_UPLOAD_MB` — maximum request/upload size in MB (default `256`)
- `CAM_AUTH_TOKEN` — enable optional single-user token authentication
- `CAM_COOKIE_SECURE=1` — mark the session cookie Secure (HTTPS deployments)
- `CAM_ALLOWED_ORIGINS` — comma-separated CORS allowlist (empty = same-origin)
- `CAM_FILE_ACCESS_ROOTS` — optional `os.pathsep`-separated allowlist for local
  `file` model source paths (unset keeps local-checkout behaviour)
- `CAM_JOB_RETENTION` — newest terminal job records kept on startup (default `200`)
- `CAM_LOG_LEVEL` — `DEBUG`/`INFO`/`WARNING`/`ERROR`/`CRITICAL` (default `INFO`)
- `CAM_LOG_FORMAT` — `text` (default) or structured `json` request/app logs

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
