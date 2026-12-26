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

## Features

- Project workspace: sidebar with collections (models, tools, materials,
  machines, processes, bounds, stock, tasks, toolpaths, export settings,
  exports), inspector editors, top bar with project switcher / save / generate
  actions
- 3D viewport (three.js via `@react-three/fiber` + `@react-three/drei`, z-up):
  STL/DXF/SVG model rendering (including copies, support bridges and
  transformations after saving), depth-colored cutting moves, rapid/safety hops,
  grid, axes, camera fit and orbit controls
- Model import (STL/DXF/SVG upload), legacy YAML flow import, project rename/save
- Machine and material libraries with built-in presets (`/api/library`), stock
  (workpiece) definitions with margins or absolute boxes
- Feeds & speeds advisor in the tool editor: calculates recommended spindle
  speed, feed, plunge feed, step-down and chip load (clamped to machine limits,
  showing warnings) and applies them to the tool
- Heightmap material-removal simulation from the toolpath editor: renders the
  simulated stock surface in the viewport with a HUD showing removed volume,
  verification badge (Verified / Review), gouge/leftover maxima, machine
  work-envelope check and a deep ↔ stock-top legend
- Toolpath generation with progress overlay; job updates arrive via the
  `/api/jobs/{id}/events` WebSocket with polling fallback
- GCode/STL export run + download links, toast notifications
- Generated toolpaths auto-load into the viewport when reopening a project

## Layout

- `src/api/` — typed fetch client (`client.ts`) and backend schema types (`types.ts`)
- `src/store/camStore.ts` — Zustand store: project document editing, selection,
  geometry/toolpath/simulation caches, library presets, job submission +
  progress watcher
- `src/three/` — 3D viewport (`Viewport.tsx`, including the heightmap
  `SimulationMesh`) and toolpath segment builder (`toolpathSegments.ts`)
- `src/features/` — `TopBar`, `Sidebar`, `defaults.ts` (new-item factories) and
  `inspector/` editors for each collection (incl. `MaterialEditor`,
  `MachineEditor`, `StockEditor`, `FeedsSpeedsAdvisor`, `SimulationPanel`)
- `src/components/fields.tsx` — shadcn `Field`-based form controls
  (number/limit/percent/axis inputs, selects, switches, checklists)
- `src/components/ui/` — shadcn/ui generated components (regenerate via CLI, avoid hand-editing)
- `src/lib/utils.ts` — shared `cn` helper

## License

GPL-3.0-or-later (inherited from PyCAM).
