"""End to end against the real, local Flagsmith stack. It reseeds the demo environment, so run it between takes,
not during one: `uv run pytest -m e2e`. The second half approves the losing experiment's rollback for real: one
complete/ call with a control decision, verified by reading Flagsmith back."""

import asyncio
import os
import subprocess
import sys

import pytest

from gavel import config
from gavel.executor import Executor
from gavel.flagsmith import reads
from gavel.store import Store
from gavel.watcher import Watcher

pytestmark = pytest.mark.e2e

EXPECTED = {
    "checkout_cta": {"inconclusive"},  # seeded just below the ship threshold; fast-forward pushes it over
    "pricing_banner": {"invalid"},
    "onboarding_tooltip": {"insufficient_data"},
    "search_ranking": {"inconclusive"},
    "exit_popup": {"losing"},
    "signup_form": {"invalid"},  # default weights left at 0: SRM null, refused, setup check names the fix
}


def test_reset_then_a_watch_tick_reaches_each_verdict_and_an_approved_rollback_lands(tmp_path):
    db = tmp_path / "smoke.db"
    env = {**os.environ, "GAVEL_DB_PATH": str(db)}
    seeded = subprocess.run([sys.executable, "scripts/seed.py"], cwd=config.ROOT, env=env, capture_output=True, text=True)
    assert seeded.returncode == 0, seeded.stdout + seeded.stderr
    assert "hero take ready at" in seeded.stdout

    os.environ["GAVEL_DB_PATH"] = str(db)
    try:
        settings = config.load()
        watcher = Watcher(Store(db), config.load)
        asyncio.run(watcher.tick(settings))
        # Flagsmith computes in under a second; allow two more ticks for a slow task processor.
        for _ in range(2):
            if all(r["observation_id"] for r in watcher.state["experiments"]):
                break
            asyncio.run(asyncio.sleep(2))
            asyncio.run(watcher.tick(settings))
        verdicts = {row["experiment"]["feature"]["name"]: row["decision"]["verdict"] for row in watcher.state["experiments"]}
        assert set(verdicts) == set(EXPECTED)
        for flag, allowed in EXPECTED.items():
            assert verdicts[flag] in allowed, f"{flag}: {verdicts[flag]}"

        signup = next(r for r in watcher.state["experiments"] if r["experiment"]["feature"]["name"] == "signup_form")
        assert signup["decision"]["fired_rule"]["id"] == "srm_unavailable"
        assert [s["check"] for s in signup["setup"]] == ["zeroed_defaults"]
        assert "--weight three_fields=50" in signup["setup"][0]["fix"]

        store = watcher.store
        popup = next(r["experiment"] for r in watcher.state["experiments"] if r["experiment"]["feature"]["name"] == "exit_popup")
        proposal = store.open_proposal(settings.env_key, popup["id"])
        assert proposal and proposal["recommendation"] == "rollback"
        store.set_proposal_status(proposal["id"], "approved", expect=("open",))
        store.log("approved", {}, actor="smoke test", proposal_id=proposal["id"], env_key=settings.env_key,
                  experiment_id=popup["id"])
        asyncio.run(Executor(store, config.load).execute(proposal["id"]))
        assert store.proposal(proposal["id"])["status"] == "executed"

        async def read_back():
            async with reads.connect(settings.mcp_url, settings.org_api_key) as reader:
                return await reader.experiment(settings.env_key, popup["id"])

        exp = asyncio.run(read_back())
        assert exp["status"] == "completed" and exp["rollout_decision"] == "control"
    finally:
        os.environ.pop("GAVEL_DB_PATH")

