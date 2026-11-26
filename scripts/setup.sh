#!/usr/bin/env bash
# One-command setup from a clean clone: Flagsmith stack, Python and UI deps, bootstrap, seeded demo.
# Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || cp .env.example .env
DOCKER_CMD=$(grep -E '^DOCKER_CMD=' .env | cut -d= -f2- || true)
DOCKER_CMD=${DOCKER_CMD:-docker}

echo "1/5 Flagsmith stack (docker compose, images pinned by digest)"
$DOCKER_CMD compose up -d

echo "2/5 Python dependencies (uv)"
uv sync

echo "3/5 Console (npm)"
(cd ui && { [ -d node_modules ] || npm ci --no-audit --no-fund; } && npm run build)

echo "4/5 Flagsmith admin user, organisation, project and API key"
uv run python scripts/bootstrap.py

echo "5/5 Demo experiments and simulated traffic"
uv run python scripts/seed.py

echo
echo "Done. Start GAVEL with: make dev   (or: uv run uvicorn gavel.api:app --port 8010)"
echo "Console: http://localhost:8010 (built) or http://localhost:5173 (dev)"
