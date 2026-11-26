#!/usr/bin/env bash
# Recreate the demo from scratch (timing in docs/MEASUREMENTS.md). New experiments get a fresh refresh limit, so each take starts clean.
# gavel-api can keep running: it re-reads .env every tick and switches to the new environment by itself.
set -euo pipefail
cd "$(dirname "$0")/.."
uv run python scripts/seed.py
