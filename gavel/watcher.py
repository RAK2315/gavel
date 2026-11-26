"""The watch loop. Every tick, for every experiment Flagsmith lists:
refresh if the ledger allows it, read the fresh results once Flagsmith has computed them, store them verbatim,
evaluate the policy, then raise, keep, or supersede a proposal. Refusals are logged once, when they first appear.
"""

import asyncio
import logging

from gavel import times
from gavel.config import Settings
from gavel.executor import plan_calls
from gavel.flagsmith import admin, reads, switch
from gavel.flagsmith.refresh import last_refresh, next_allowed, refresh_due
from gavel.flagsmith.types import FlagsmithRefused, FlagsmithUnavailable
from gavel.flagsmith.writes import Writer
from gavel.policy import templates
from gavel.policy.engine import Snapshot, evaluate
from gavel.policy.schema import load_compiled
from gavel.policy.setup_check import check_setup, weights_by_key
from gavel.store import Store

log = logging.getLogger("gavel.watcher")
ACTIONABLE = ("ship", "rollback", "stop_inconclusive")
COMPUTE_GRACE_SECONDS = 1.5


class Watcher:
    def __init__(self, store: Store, settings_loader):
        self.store = store
        self.settings_loader = settings_loader
        self.wake = asyncio.Event()
        self.state = {"running": False, "last_tick_at": None, "error": None, "env_key": None, "experiments": [],
                      "policy_hash": None, "actions_enabled": None}

    async def run_forever(self) -> None:
        self.state["running"] = True
        while True:
            settings = self.settings_loader()
            try:
                await self.tick(settings)
                self.state["error"] = None
            except (FlagsmithUnavailable, FlagsmithRefused) as e:
                self.state["error"] = {"code": getattr(e, "where", "flagsmith"), "message": str(e)}
                log.warning("tick failed: %s", e)
            except Exception as e:
                self.state["error"] = {"code": "internal", "message": str(e)}
                log.exception("tick failed")
            self.state["last_tick_at"] = times.iso(times.now())
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=settings.tick_seconds)
            except TimeoutError:
                pass
            self.wake.clear()

    def poke(self) -> None:
        """Run the next tick now, so the console shows an execution's result without waiting for the timer."""
        self.wake.set()

    async def tick(self, settings: Settings) -> None:
        env = settings.env_key
        self.state["env_key"] = env
        if not env:
            self.state["experiments"] = []
            return
        policy = load_compiled()
        phash = policy.digest()
        if phash != self.state["policy_hash"]:
            if self.state["policy_hash"] is not None:
                self.store.log("policy_applied", {"policy_hash": phash, "previous": self.state["policy_hash"]},
                               env_key=env)
            self.state["policy_hash"] = phash

        actions = switch.read(settings)
        if actions.enabled != self.state["actions_enabled"]:
            self.store.log("actions_switch", actions.as_dict(), env_key=env)
            self.state["actions_enabled"] = actions.enabled

        writer = Writer(settings.api_url, settings.org_api_key)
        rows = []
        async with reads.connect(settings.mcp_url, settings.org_api_key) as reader:
            for exp in sorted(await reader.list_experiments(env), key=lambda e: e["id"]):
                rows.append(await self._watch_one(env, exp, policy, phash, reader, writer, settings))
        self.state["experiments"] = rows

    async def _watch_one(self, env, exp, policy, phash, reader, writer, settings) -> dict:
        now = times.now()
        exp_id = exp["id"]
        latest = self.store.latest_observation(env, exp_id)
        is_final = bool(latest and latest["is_final"])
        if exp["status"] in ("running", "completed") and not is_final:
            await refresh_due(writer, self.store, env, exp_id, now)

        # Read once Flagsmith has had a moment to compute after the last accepted refresh. Reads are not rate
        # limited, so with no observation yet, read every tick until Flagsmith has results.
        refreshed = last_refresh(self.store, env, exp_id)
        after_refresh = bool(refreshed) and (latest is None or latest["observed_at"] <= refreshed) \
            and times.iso(now) >= times.iso(times.later(times.parse(refreshed), COMPUTE_GRACE_SECONDS))
        if after_refresh or latest is None:
            results = await reader.results(env, exp_id)
            exposures = await reader.exposures(env, exp_id)
            if _computed(results) and _computed(exposures):
                self.store.add_observation(env, exp_id, results, exposures)
                latest = self.store.latest_observation(env, exp_id)

        if "experiment_rollout" not in exp:
            exp = await reader.experiment(env, exp_id)
        snapshot = Snapshot(exp, latest["results"] if latest else None, latest["exposures"] if latest else None)
        decision = evaluate(snapshot, policy, now)
        weights = None
        if exp["status"] == "running":
            weights = weights_by_key(exp, await admin.default_weights(settings.api_url, settings.org_api_key, env,
                                                                       exp["feature"]["id"]))
        setup = check_setup(exp, weights, settings.project_id, env)
        if exp["status"] == "running" and latest:
            self._handle(env, exp, decision, latest, phash, settings)
        elif (stale := self.store.open_proposal(env, exp_id)) is not None:
            self.store.set_proposal_status(stale["id"], "superseded", expect=("open",))
            self.store.log("superseded", {"by_recommendation": "none", "reason": f"experiment is {exp['status']}"},
                           proposal_id=stale["id"], env_key=env, experiment_id=exp_id)
        return {"experiment": exp, "decision": decision, "observation_id": latest["id"] if latest else None,
                "next_refresh_at": next_allowed(self.store, env, exp_id),
                "explanation": {"text": templates.explain(decision)}, "setup": setup}

    def _handle(self, env, exp, decision, obs, phash, settings) -> None:
        exp_id = exp["id"]
        open_p = self.store.open_proposal(env, exp_id)
        latest_p = self.store.latest_proposal(env, exp_id)
        same = open_p and (open_p["recommendation"], open_p["winner_key"]) == (decision["recommendation"],
                                                                             decision["winner_key"])
        if open_p and not same:
            self.store.set_proposal_status(open_p["id"], "superseded", expect=("open",))
            self.store.log("superseded", {"by_recommendation": decision["recommendation"],
                                          "verdict": decision["verdict"]},
                           proposal_id=open_p["id"], env_key=env, experiment_id=exp_id)

        if decision["recommendation"] in ACTIONABLE:
            busy = latest_p and latest_p["status"] in ("approved", "executing", "executed", "failed")
            rejected_here = latest_p and latest_p["status"] == "rejected" and latest_p["observation_id"] == obs["id"]
            if same or busy or rejected_here:
                return
            calls = plan_calls(env, exp, decision, settings.project_id)
            pid = self.store.add_proposal(env, exp_id, obs["id"], decision, calls, phash)
            self.store.log("proposal_raised", _summary(decision, obs), proposal_id=pid, env_key=env, experiment_id=exp_id)
            return

        if decision["verdict"] in ("invalid", "insufficient_data"):
            key = _summary(decision, obs)
            last = self.store.last_verdict_log(env, exp_id)
            if not (last and last["kind"] == "refusal" and _same_refusal(last["payload"], key)):
                self.store.log("refusal", key, env_key=env, experiment_id=exp_id)


def _computed(obj: dict | None) -> bool:
    """Flagsmith has finished the refresh we asked for. Uses Flagsmith's own timestamps, never the host clock.
    Final results are the exception: their as_of is the experiment's ended_at, which predates the request."""
    if not obj or obj.get("payload") is None or not obj.get("as_of"):
        return False
    return bool(obj.get("is_final")) or obj["as_of"] >= (obj.get("refresh_requested_at") or "")


def _summary(decision: dict, obs: dict) -> dict:
    return {"verdict": decision["verdict"], "recommendation": decision["recommendation"],
            "winner_key": decision["winner_key"], "rule": decision["fired_rule"]["id"],
            "reason": decision["refusal_reason"], "observation_id": obs["id"],
            "as_of": obs["results_as_of"], "source": reads.RESULTS_SOURCE}


def _same_refusal(a: dict, b: dict) -> bool:
    return (a.get("verdict"), a.get("rule")) == (b.get("verdict"), b.get("rule"))
