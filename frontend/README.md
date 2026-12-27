# PyCAM Web — Frontend

React + TypeScript + Vite UI for the PyCAM web rebuild, styled with
Tailwind CSS v4 and built on shadcn/ui components (base-nova style).

## Development

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173, proxies /api to http://127.0.0.1:8000
```

Start the backend in another terminal:

```bash
cd backend
uv run uvicorn cam.main:app --reload --port 8000
```

If the API runs elsewhere, point the dev proxy at it:
`CAM_API_URL=http://127.0.0.1:8010 npm run dev`.

## Scripts

- `npm run dev` — Vite dev server with API proxy
- `npm run build` — type-check (`tsc -b`) and production build to `dist/`
- `npm run lint` — ESLint
- `npm run test:e2e` — Playwright E2E suite (`e2e/`, starts a temporary backend on port 8010; build first)
- `npm run test:e2e:ui` — Playwright UI mode

## Features

- Project workspace: sidebar with collections (models, tools, materials,
  machines, processes, bounds, stock, tasks, toolpaths, export settings,
  exports), inspector editors, top bar with project switcher / save / generate
  actions
- Job history dialog (top bar history icon): recent generation/export/
  simulation/report jobs with status, progress, timestamps, errors, cancel for
  active jobs, report/export download links, refresh and clear-completed.
- Library portability: **Export library** / **Import library** JSON buttons in
  the New project dialog; optional preloaded library backup/restore.
- Optional token login screen when the backend sets `CAM_AUTH_TOKEN`;
  offline/backend-unreachable banner with retry; React error boundary; `?`
  shortcut help dialog; aria-live job progress; linked labels on form fields.
- Viewer payloads (geometry, toolpaths, backplots, simulation heights) are
  fetched via typed-array binary transport when the server supports it, with
  automatic JSON fallback.
- Undo/redo history (up to 80 snapshots, rapid edits to the same field coalesced)
  with top bar Undo/Redo buttons and keyboard shortcuts: `Ctrl/Cmd+Z` undo,
  `Ctrl/Cmd+Shift+Z` or `Ctrl+Y` redo, `Ctrl/Cmd+S` save. Tooltips show the
  action being undone/redone; undo/redo restores selection, clears stale
  simulation/timeline caches, reloads model geometries and keeps history across
  saves until the project is switched/replaced
- Custom library items: machine, material and process editors offer
  **Save current as preset** dialogs and delete buttons for custom presets;
  presets load from the combined built-in/custom library and are persisted via
  the backend library API
- Custom project templates: top bar **Save project as template** (bookmark
  button, name + optional description) saves the current project setup;
  New project lists custom templates with a `(custom)` marker and delete
  button, and creates projects from them via the template API
- Project lifecycle & data safety: **Duplicate project**, **Export project as
  YAML** and **Delete project** (with confirmation dialog) actions; unsaved
  changes are guarded when switching projects, creating/importing a project
  (Save & continue / Discard changes / Cancel) and via the browser
  `beforeunload` prompt
- 3D viewport (three.js via `@react-three/fiber` + `@react-three/drei`, z-up):
  STL/DXF/SVG model rendering (including copies, support bridges and
  transformations after saving), depth-colored cutting moves, rapid/safety hops,
  grid, axes, camera fit and orbit controls; large model geometry is served
  cached and transparently gzip-compressed by the backend
- Model import (STL/DXF/SVG upload), legacy YAML flow import, project rename/save
- New-project dialog with built-in **project templates** (aluminum rough +
  finish, wood profiling GRBL, steel facing) from `/api/library`: shows template
  summary/notes, creates via `POST /api/projects` with a template id, and binds
  empty template task collision lists to the first imported model automatically
  (with a binding toast)
- Machine and material libraries with built-in presets (`/api/library`), stock
  (workpiece) definitions with margins or absolute boxes
- Feeds & speeds advisor in the tool editor: calculates recommended spindle
  speed, feed, plunge feed, step-down and chip load (clamped to machine limits,
  showing warnings) and applies them to the tool
- Heightmap material-removal simulation from the toolpath editor: renders the
  simulated stock surface in the viewport with a HUD showing removed volume,
  verification badge (Verified / Review), gouge/leftover maxima, machine
  work-envelope check and a deep ↔ stock-top legend
- Verification report downloads from the simulation panel: **HTML report**
  (printable page with setup, statistics, verification verdicts, machine
  envelope, timeline and warnings) and **JSON report**; both run as cancellable
  background jobs (progress overlay + Cancel), reuse stored simulations when
  valid, and download the generated file from the job's report endpoint using
  the server filename (`<project>_<toolpath>_verification.html|json`)
- Simulation and verification report work runs through the same background job
  pipeline as generation/exports: progress card + top bar **Cancel**, active job
  recovery after reload, and cancellation-safe persistence. Simulation results
  are persisted server-side and reloaded after opening a project or selecting a
  generated toolpath without recomputing; the panel also loads stored results
  lazily for other generated toolpaths
- Kinematics timeline & playback: viewport toolbar with play/pause, timeline
  scrubber, speed factor (0.5×–8×) and an animated cutter marker honoring the
  tool shape; the toolpath editor shows the estimated duration breakdown
  (cutting / rapid / tool change) and a **Compare machines** table with
  work-envelope fit badges. Clicking a row switches the playback machine.
  Machine editor exposes rapid feed, acceleration and tool-change time.
- Vitest unit tests for the timeline playback math (`npm run test`)
- Multi-tool programs: sidebar **Programs** collection with an ordered list
  editor (add/remove/reorder toolpaths, tool labels, comment), program timing
  & tool list (cutting / rapid / tool-change totals, per-tool shapes); exports
  support source type **Program(s)** and LinuxCNC / GRBL / Marlin dialects
  (dialect also selectable on machines); the playback cutter marker follows
  the active segment's tool shape
- Toolpath generation with progress overlay; job updates arrive via the
  `/api/jobs/{id}/events` WebSocket with polling fallback
- Long-running job control: the job progress card and the top bar show a
  **Cancel** button while a toolpath/task generation or export is running
  (`DELETE /api/jobs/{id}`, cancelling spinner, toast, Generate re-enabled).
  Active unfinished jobs are resumed on bootstrap/page reload so progress and
  Cancel stay available; cancelled jobs leave no stored result
- GCode/STL export run + download links, toast notifications
- G-code import & backplot: sidebar **G-code** section lists uploaded `.nc` /
  `.ngc` / `.gcode` / `.tap` assets with upload progress indicator; clicking an
  entry loads a backplot rendered in the viewport (rapid moves + depth-colored
  cuts, arcs flattened) with a HUD (lines/moves/rapid/cut/arc counts, tools,
  duration, distance, import warnings), an animated playback bar/cutter marker
  driven by the parsed timeline, and cached re-showing
- Generated toolpaths auto-load into the viewport when reopening a project

## Layout

- `src/api/` — typed fetch client (`client.ts`) and backend schema types (`types.ts`)
- `src/store/camStore.ts` — Zustand store: project document editing, selection,
  geometry/toolpath/simulation caches, library presets, job submission +
  progress watcher
- `src/three/` — 3D viewport (`Viewport.tsx`, including the heightmap
  `SimulationMesh`, G-code backplot layer/HUD, cutter marker and playback
  toolbar), timeline playback math (`timelinePlayback.ts` + Vitest tests) and
  toolpath segment builder (`toolpathSegments.ts`)
- `src/features/` — `TopBar`, `Sidebar`, `NewProjectDialog`, `ProjectDialogs`
  (unsaved-changes and delete confirmations), `PresetDialogs` (save preset,
  save template including optional models, custom preset list),
  `JobHistoryPanel`, `ShortcutsDialog`, `defaults.ts` (new-item factories)
  and `inspector/` editors for each collection (incl. `MaterialEditor`,
  `MachineEditor`, `StockEditor`, `ProgramEditor`, `FeedsSpeedsAdvisor`,
  `SimulationPanel`)
- `src/api/binary.ts` — `PCBM` binary container decoder and geometry/toolpath/
  backplot/simulation adapters; `src/components/ErrorBoundary.tsx`
- `e2e/` — Playwright specs, fixtures and server helper
- `src/components/fields.tsx` — shadcn `Field`-based form controls
  (number/limit/percent/axis inputs, selects, switches, checklists)
- `src/components/ui/` — shadcn/ui generated components (regenerate via CLI, avoid hand-editing)
- `src/lib/utils.ts` — shared `cn` helper

## License

GPL-3.0-or-later (inherited from PyCAM).
