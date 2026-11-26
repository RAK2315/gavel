#!/usr/bin/env bash
# Judge quick start: unit tests, then the console replaying a recorded real run (gavel/replay.py).
# Needs uv and Node only. Nothing here talks to Flagsmith, GitHub or any model.
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --quiet
uv run pytest -m "not e2e" -q
(cd ui && npm ci --silent && npm run build --silent)
echo "Open http://127.0.0.1:8010 : a replay of a recorded run, labelled 'not live' in the top bar."
uv run uvicorn gavel.replay:app --host 127.0.0.1 --port 8010
