[![Build Status](https://travis-ci.org/SebKuzminsky/pycam.svg?branch=master)](https://travis-ci.org/SebKuzminsky/pycam)

# PyCAM: a toolpath generator

PyCAM generates toolpaths (GCode) based on 2D or 3D models for 3-axis CNC machining.


## Running

Extract the archive or clone the repository.

Graphical Interface: `pycam/run_gui.py`

Scripted Toolpath Processing: `pycam/run_cli.py FLOW_SPECIFICATION_FILE`


## Resources

See the [documentation](http://pycam.sourceforge.net/introduction/) for a short introduction.

* [Website / Documentation](http://pycam.sf.net/)
* [Getting started](http://pycam.sf.net/getting-started.md)
* [FAQ](http://pycam.sf.net/faq.md)
* [Video tutorials](http://vimeo.com/channels/pycam)
* [Screenshots](http://pycam.sourceforge.net/screenshots/)
* [Mailing lists](https://sourceforge.net/p/pycam/mailman/)


## Development

* [Code Repository](https://github.com/SebKuzminsky/pycam)
* [Issue Tracker](https://github.com/SebKuzminsky/pycam/issues)


## Contributors

* Lode Leroy: initiated the project; developed the toolpath generation,
  collision detection, geometry, Tk interface, ...
* Lars Kruse: GTK interface and many features
* Paul: GCode stepping precision
* Arthur Magill: distutils packaging
* Sebastian Kuzminsky: debian packaging
* Nicholas Humfrey: documentation, recovery of old sourceforge-wiki
* Piers Titus van der Torren: documentation
* Reuben Rissler: gtk3 migration


## Web rebuild

This repository is being rebuilt as a modern web service: a FastAPI backend
with the CAM engine ported from the legacy code under `backend/`, and a
React + Tailwind + shadcn/ui frontend under `frontend/`.

See [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md).

### Docker (single image)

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

### Keyboard shortcuts

- `Ctrl/Cmd+Z` — undo, `Ctrl/Cmd+Shift+Z` or `Ctrl+Y` — redo
- `Ctrl/Cmd+S` — save project

### Saved presets and templates

Machine, material and process editors can save the current settings as custom
presets; any project can be saved as a custom template from the top bar
(bookmark icon) and selected when creating a new project. Custom library items
are persisted in `/api/library` alongside the built-ins and can be deleted from
the editor / New project dialog.
