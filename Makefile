.PHONY: setup reset dev api ui test smoke lint typecheck policy judge

setup:
	bash scripts/setup.sh

reset:
	bash scripts/reset-demo.sh

dev:
	$(MAKE) -j2 api ui

api:
	uv run uvicorn gavel.api:app --host 127.0.0.1 --port 8010

ui:
	cd ui && npx vite --port 5173

test:
	uv run pytest -m "not e2e"

smoke:
	uv run pytest -m e2e

lint:
	uv run ruff check .

typecheck:
	cd ui && npx tsc --noEmit

policy:
	uv run python -m gavel.policy.compiler

# Judges: the console on a recorded real run. No Docker, no Flagsmith account, no keys.
judge:
	bash scripts/judge.sh
