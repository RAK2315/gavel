"""Runs an approved proposal, one step at a time: check the gate, log the intent, make the call, log it applied, verify.

Gate, checked before every step: the proposal's latest human decision must be an approval with no failure or block
logged after it, and GAVEL's actions switch in Flagsmith must read on. Anything that stops a run (an error, a block)
means a person has to approve again; nothing is retried on its own.

Crash safety: the intent is written before every call. On startup, reconcile() looks at proposals that were mid-run
when the process died, asks Flagsmith what actually happened to each dangling intent, and continues from the first
step not done. That continues the same approved run; it never revives a failed or blocked one.

On Flagsmith 2.295, `complete/` takes a rollout decision and writes it to the flag's environment default, so one
call both ends the experiment and serves the winner (or control) to every identity (docs/SPIKE.md, finding 2).
"""

import logging
import os

from gavel import pr_writer, times
from gavel.config import Settings
from gavel.flagsmith import reads, switch
from gavel.flagsmith.writes import Writer, experiment_path
from gavel.policy.setup_check import rollout_split, weight_command
from gavel.store import Store

log = logging.getLogger("gavel.executor")

# The only Flagsmith write an approval can trigger. tests/test_executor.py fails if any other write is attempted.
FLAGSMITH_WRITE_STEPS = ("complete",)
GATE_KINDS = ("approved", "rejected", "error", "blocked")


def complete_body(experiment: dict, keep: str) -> dict:
    """Ship a variant, or keep control for a rollback or an inconclusive stop."""
    if keep == "control":
        return {"rollout_decision": "control"}
    option = next(o["id"] for o in experiment["feature"]["multivariate_options"] if o["key"] == keep)
    return {"rollout_decision": "variant", "rollout_variant": option}


def undo_plan(experiment: dict, project_id: str, env_key: str) -> dict:
    """How a person reverses each step. Shown before approval and after the run; GAVEL never runs any of it."""
    flag = experiment["feature"]["name"]
    split = rollout_split(experiment)
    complete = {"what": "Completing cannot be reopened. To serve the experiment's split again, set the flag's "
                        "default weights back to it:", "cli": weight_command(flag, split, project_id, env_key)} if split \
        else {"what": "Completing cannot be reopened. Set the flag's default weights in Flagsmith to the split you want.",
              "cli": None}
    return {"complete": complete,
            "pr": {"what": "Close the cleanup pull request without merging. Nothing reaches main until someone merges it.",
                   "cli": None}}


def plan_calls(env_key: str, experiment: dict, decision: dict, project_id: str = "") -> list[dict]:
    keep = decision["winner_key"]
    flag = experiment["feature"]["name"]
    losers = [a for a in ["control", *(o["key"] for o in experiment["feature"]["multivariate_options"])] if a != keep]
    root = experiment_path(env_key, experiment["id"])
    undo = undo_plan(experiment, project_id, env_key)
    return [
        {"step": "complete", "kind": "flagsmith", "method": "POST", "path": f"{root}/complete/",
         "body": complete_body(experiment, keep), "undo": undo["complete"]},
        {"step": "pr", "kind": "git", "method": "GIT", "path": "demo-app",
         "body": {"flag": flag, "keep": keep, "delete": losers}, "undo": undo["pr"]},
    ]


def approval_is_live(store: Store, proposal_id: int) -> bool:
    """True only if the latest human decision or stop on this proposal is an approval."""
    rows = [r for r in store.log_rows(proposal_id=proposal_id) if r["kind"] in GATE_KINDS]
    return bool(rows) and rows[-1]["kind"] == "approved"


def _applied_steps(store: Store, proposal_id: int) -> set[str]:
    """Steps that are really done. complete counts only once a fresh Flagsmith read confirmed it,
    so a 200 that did not take effect is retried, never skipped."""
    rows = store.log_rows(proposal_id=proposal_id)
    applied = {r["payload"].get("step") for r in rows if r["kind"] == "applied"}
    confirmed = {r["payload"].get("step") for r in rows if r["kind"] == "verified" and r["payload"].get("ok")}
    done = {s for s in applied if s not in FLAGSMITH_WRITE_STEPS or s in confirmed}
    done |= {r["payload"].get("step") for r in rows if r["kind"] == "reconciled" and r["payload"].get("found") == "done"}
    return done


async def _step_done_in_flagsmith(reader, env_key: str, proposal: dict, step: dict) -> bool:
    if step["step"] != "complete":
        return False
    exp = await reader.experiment(env_key, proposal["experiment_id"])
    if exp.get("status") != "completed":
        return False
    want = step["body"]
    # Flagsmith echoes the decision on the experiment; older payloads without it count on status alone.
    if "rollout_decision" in exp and exp["rollout_decision"] != want["rollout_decision"]:
        return False
    return not ("rollout_variant" in want and "rollout_variant" in exp and exp["rollout_variant"] != want["rollout_variant"])


class Executor:
    def __init__(self, store: Store, settings_loader, writer_factory=Writer, connect=reads.connect, actions=None):
        self.store = store
        self.settings_loader = settings_loader
        self.writer_factory = writer_factory
        self.connect = connect
        self.actions = actions or switch.read

    def _log(self, kind: str, proposal: dict, payload: dict) -> None:
        self.store.log(kind, payload, proposal_id=proposal["id"], env_key=proposal["env_key"],
                       experiment_id=proposal["experiment_id"])

    def _gate(self, proposal: dict, settings: Settings) -> str | None:
        """Why this step may not run, or None. Checked before every step, so a mid-run change stops at the next one."""
        if not approval_is_live(self.store, proposal["id"]):
            return "no live approval: the latest decision on this proposal is not an approval"
        state = self.actions(settings)
        if not state.enabled:
            return f"actions are off in Flagsmith ({state.detail})"
        return None

    async def execute(self, proposal_id: int) -> None:
        settings: Settings = self.settings_loader()
        proposal = self.store.proposal(proposal_id)
        if not self.store.set_proposal_status(proposal_id, "executing", expect=("approved", "executing")):
            return
        env_key = proposal["env_key"]
        writer = self.writer_factory(settings.api_url, settings.org_api_key)
        try:
            async with self.connect(settings.mcp_url, settings.org_api_key) as reader:
                done = _applied_steps(self.store, proposal_id)
                for step in proposal["planned_calls"]:
                    if step["step"] in done:
                        continue
                    blocked = self._gate(proposal, settings)
                    if blocked:
                        self._log("blocked", proposal, {"step": step["step"], "reason": blocked})
                        self.store.set_proposal_status(proposal_id, "failed")
                        return
                    self._log("intent", proposal, {"step": step["step"], "method": step["method"], "path": step["path"],
                                                   "body": step["body"]})
                    result = await self._run_step(step, proposal, writer, reader, settings)
                    if settings.crash_after == f"{step['step']}:call":
                        log.error("GAVEL_CRASH_AFTER=%s: exiting after the call, before logging it", settings.crash_after)
                        os._exit(3)
                    self._log("applied", proposal, {"step": step["step"], **result})
                    if step["step"] in FLAGSMITH_WRITE_STEPS:
                        ok = await _step_done_in_flagsmith(reader, env_key, proposal, step)
                        self._log("verified", proposal, {"step": step["step"], "ok": ok,
                                                         "source": "flagsmith:get_experiment"})
                        if not ok:
                            raise RuntimeError(f"{step['step']} did not take effect in Flagsmith")
                    if settings.crash_after == step["step"]:
                        log.error("GAVEL_CRASH_AFTER=%s: exiting on purpose to test reconcile", step["step"])
                        os._exit(3)
            self.store.set_proposal_status(proposal_id, "executed")
        except Exception as e:
            log.exception("execution of proposal %s failed", proposal_id)
            self._log("error", proposal, {"message": str(e)[:500]})
            self.store.set_proposal_status(proposal_id, "failed")

    async def _run_step(self, step: dict, proposal: dict, writer: Writer, reader, settings: Settings) -> dict:
        env_key, exp_id = proposal["env_key"], proposal["experiment_id"]
        if step["step"] == "complete":
            out = await writer.complete(env_key, exp_id, step["body"])
            if out.transitioned:
                return {"status": 200}
            exp = await reader.experiment(env_key, exp_id)
            if exp["status"] == "completed":
                # A retried complete returns 400; the experiment being completed is what matters.
                return {"status": 400, "note": "already completed, counted as applied"}
            raise RuntimeError(f"complete refused: {out.body}")
        if step["step"] == "pr":
            b = step["body"]
            pr = pr_writer.open_pr(settings.demo_app_path, settings.demo_app_remote, b["flag"], b["keep"], b["delete"],
                                   proposal["id"], pr_body(proposal))
            return {k: pr.get(k) for k in ("branch", "commit", "stat", "title", "pushed", "url", "diff", "already_existed",
                                           "patch")}
        raise ValueError(f"unknown step {step['step']}")

    async def reconcile(self) -> None:
        """After a crash: compare logged intents with Flagsmith's real state, then finish the same approved run.
        Only proposals that were mid-run continue. A failed or blocked proposal waits for a person to approve again."""
        settings = self.settings_loader()
        for proposal in self.store.proposals_with_status("approved", "executing"):
            done = _applied_steps(self.store, proposal["id"])
            rows = self.store.log_rows(proposal_id=proposal["id"])
            dangling = list(dict.fromkeys(r["payload"]["step"] for r in rows
                                          if r["kind"] == "intent" and r["payload"]["step"] not in done))
            try:
                async with self.connect(settings.mcp_url, settings.org_api_key) as reader:
                    for name in dangling:
                        step = next(s for s in proposal["planned_calls"] if s["step"] == name)
                        found = "done" if await _step_done_in_flagsmith(reader, proposal["env_key"], proposal, step) \
                            else "not_done"
                        self._log("reconciled", proposal, {"step": name, "found": found,
                                                           "source": "flagsmith:get_experiment"})
            except Exception as e:
                log.warning("reconcile could not reach Flagsmith for proposal %s: %s", proposal["id"], e)
                continue
            await self.execute(proposal["id"])


def pr_body(proposal: dict) -> str:
    d = proposal["decision"]
    ev = "\n".join(f"- `{e['field']}` = {e['value']} ({e['source']})" for e in d["evidence"] if e["value"] is not None)
    return (f"GAVEL closed this experiment after a human approved it.\n\n"
            f"**Verdict:** {d['verdict']}, **recommendation:** {d['recommendation']}, **kept:** {d['winner_key']}\n\n"
            f"**Rule:** {d['fired_rule']['text']}\n\n`{d['fired_rule']['compiled']}`\n\n"
            f"**Evidence (read from Flagsmith, not computed by GAVEL):**\n{ev}\n\n"
            f"Proposal #{proposal['id']} at {times.iso(times.now())}. Traffic in this demo is simulated.")
