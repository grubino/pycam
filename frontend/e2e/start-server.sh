#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PORT="${E2E_PORT:-8010}"
DATA_DIR="${E2E_DATA_DIR:-$ROOT/.e2e-data}"

rm -rf "$DATA_DIR"
mkdir -p "$DATA_DIR"
export CAM_DATA_DIR="$DATA_DIR"
export CAM_STATIC_DIR="$ROOT/frontend/dist"
export CAM_MAX_CPUS=1
unset CAM_SYNC_JOBS CAM_AUTH_TOKEN || true

cd "$ROOT/backend"
if [ -x .venv/bin/python ]; then
  exec .venv/bin/python -m uvicorn cam.main:app --host 127.0.0.1 --port "$PORT" --log-level warning
else
  exec uv run uvicorn cam.main:app --host 127.0.0.1 --port "$PORT" --log-level warning
fi
