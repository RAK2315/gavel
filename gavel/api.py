"""gavel-api: thin routes for the console. Every statistic it returns is copied out of a stored Flagsmith response."""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from gavel import config, pr_writer, times
from gavel.executor import Executor
from gavel.flagsmith import switch
from gavel.flagsmith.reads import EXPOSURES_SOURCE, RESULTS_SOURCE
from gavel.flagsmith.refresh import next_allowed
from gavel.flagsmith.writes import Writer
from gavel.github_approvals import GitHubApprovals
from gavel.policy import templates
from gavel.policy.schema import POLICY_MD, load_compiled
from gavel.store import Store
from gavel.watcher import Watcher
from sim import simulator
from sim.scenarios import SCENARIOS

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
UI_DIST = config.ROOT / "ui" / "dist"
GITHUB_POLL_SECONDS = 4

store = Store(config.load().db_path)
watcher = Watcher(store, config.load)
executor = Executor(store, config.load)
_tasks: set[asyncio.Task] = set()
_main_loop: list[asyncio.AbstractEventLoop] = []


def _spawn(coro) -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        # Called from the GitHub poller's worker thread: hand the run to the server's event loop.
        asyncio.run_coroutine_threadsafe(coro, _main_loop[0])
        return
    task = loop.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def _flag_of(p: dict) -> str:
    row = next((r for r in watcher.state["experiments"] if r["experiment"]["id"] == p["experiment_id"]), None)
    return row["experiment"]["feature"]["name"] if row else next(
        (c["body"]["flag"] for c in p["planned_calls"] if c["step"] == "pr"), f"experiment {p['experiment_id']}")


async def github_loop() -> None:
    gh = GitHubApprovals(store, config.load, lambda *a: approve_proposal(*a), lambda *a: reject_proposal(*a), _flag_of,
                         simulated=lambda flag: flag in SCENARIOS)
    while True:
        try:
            await asyncio.to_thread(gh.tick)
        except Exception:
            logging.getLogger("gavel.github").exception("GitHub approvals tick failed")
        await asyncio.sleep(GITHUB_POLL_SECONDS)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _main_loop.append(asyncio.get_running_loop())
    _spawn(executor.reconcile())
    _spawn(watcher.run_forever())
    _spawn(github_loop())
    yield


app = FastAPI(title="GAVEL", lifespan=lifespan)


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@app.exception_handler(HTTPException)
async def http_error(_req, exc: HTTPException):
    return _error(exc.status_code, "request", str(exc.detail))


def _metric(results: dict | None, metric_id) -> dict:
    payload = (results or {}).get("payload") or {}
    return next((m for m in payload.get("metrics", []) if m["metric_id"] == metric_id), {})


def _arms(results: dict | None, metric_id) -> list[dict]:
    return [{"key": k, "n": v["n"], "conversions": v["sum"]} for k, v in _metric(results, metric_id).get("variants", {}).items()]


def _inference(results: dict | None, metric_id) -> list[dict]:
    inference = _metric(results, metric_id).get("inference") or {}
    return [{"key": k, **v} if v else {"key": k, "null": True} for k, v in inference.items()]


def _approver(proposal_id: int) -> str | None:
    rows = store.log_rows(proposal_id=proposal_id)
    return next((r["actor"] for r in reversed(rows) if r["kind"] in ("approved", "rejected")), None)


def _github(proposal_id: int) -> dict | None:
    issue = store.github_issue(proposal_id)
    s = config.load()
    return {"url": issue["url"], "number": issue["number"], "approvers": list(s.github_approvers)} if issue else None


def _cleanup_pr(proposal_id: int) -> dict | None:
    rows = store.log_rows(proposal_id=proposal_id)
    return next((r["payload"] for r in reversed(rows) if r["kind"] == "applied" and r["payload"].get("step") == "pr"), None)


def _serving(exp: dict) -> tuple[list[dict], str]:
    """What Flagsmith serves now, per variant. While running that is the experiment's rollout override; once completed
    it is the flag's environment default, which the rollout decision wrote. Control has no allocation of its own in
    Flagsmith: it gets whatever the variants leave, so its share is labelled as that remainder."""
    options = exp["feature"]["multivariate_options"]
    if exp.get("experiment_rollout"):
        alloc = {v["multivariate_feature_option"]: v["percentage_allocation"]
                 for v in exp["experiment_rollout"].get("multivariate_feature_state_values", [])}
        source = "flagsmith:get_experiment, experiment_rollout"
    elif exp["status"] == "completed":
        alloc = {o["id"]: o.get("default_percentage_allocation") for o in options}
        source = "flagsmith:get_experiment, environment default written by the rollout decision"
    else:
        return ([{"key": "control", "is_control": True, "rollout_pct": None}]
                + [{"key": o["key"], "is_control": False, "rollout_pct": None} for o in options], "")
    variants = [{"key": "control", "is_control": True, "remainder": True,
                 "rollout_pct": max(0.0, 100 - sum(a or 0 for a in alloc.values()))}]
    variants += [{"key": o["key"], "is_control": False, "rollout_pct": alloc.get(o["id"])} for o in options]
    return variants, source


def _stopped_because(proposal_id: int) -> dict | None:
    """Why the last run stopped, when it failed or was blocked: shown on the card before a fresh approval."""
    rows = [r for r in store.log_rows(proposal_id=proposal_id) if r["kind"] in ("approved", "error", "blocked")]
    if not rows or rows[-1]["kind"] == "approved":
        return None
    return {"kind": rows[-1]["kind"], "at": rows[-1]["at"], **rows[-1]["payload"]}


def _timeline(proposal_id: int) -> dict:
    """Decision-log timestamps for one run, as recorded. The console shows them as measured times."""
    rows = store.log_rows(proposal_id=proposal_id)

    def at(kind: str, step: str | None = None) -> str | None:
        return next((r["at"] for r in reversed(rows) if r["kind"] == kind
                     and (step is None or r["payload"].get("step") == step)), None)

    return {"raised": at("proposal_raised"), "approved": at("approved"), "complete_verified": at("verified", "complete"),
            "pr_opened": at("applied", "pr")}


def _final_pending_until(exp: dict, obs: dict | None, next_refresh_at: str | None) -> str | None:
    if exp["status"] != "completed" or (obs and obs["is_final"]):
        return None
    return next_refresh_at


@app.get("/api/health")
async def health():
    s = config.load()
    err = watcher.state["error"]
    flagsmith_ok = await Writer(s.api_url, s.org_api_key).health()
    mcp_ok = not (err and err["code"] == "mcp")
    return {"flagsmith": "ok" if flagsmith_ok else "unreachable", "mcp": "ok" if mcp_ok else "unreachable",
            "env_key": s.env_key, "actions": switch.read(s).as_dict(),
            "watcher": {"last_tick_at": watcher.state["last_tick_at"], "running": watcher.state["running"],
                        "error": err}}


@app.get("/api/experiments")
async def experiments():
    s = config.load()
    if watcher.state["error"] and watcher.state["error"]["code"] in ("mcp", "api", "flagsmith"):
        return _error(503, "flagsmith_unreachable", watcher.state["error"]["message"])
    rows = []
    for row in watcher.state["experiments"]:
        exp, decision = row["experiment"], row["decision"]
        obs = store.observation(row["observation_id"]) if row["observation_id"] else None
        open_p = store.open_proposal(s.env_key, exp["id"])
        last_p = store.latest_proposal(s.env_key, exp["id"])
        # A failed run waits for a fresh approval, so it gets the approval card again, like an open proposal.
        awaiting = open_p or (last_p if last_p and last_p["status"] == "failed" else None)
        variants, serving_source = _serving(exp)
        latest = None
        if obs and (obs["results"] or {}).get("payload") is not None:
            mid = decision.get("primary_metric_id")
            latest = {"observed_at": obs["observed_at"], "as_of": obs["results_as_of"], "is_final": bool(obs["is_final"]),
                      "source": RESULTS_SOURCE, "exposures_source": EXPOSURES_SOURCE,
                      "arms": _arms(obs["results"], mid), "inference": _inference(obs["results"], mid),
                      "srm_p_value": obs["results"]["payload"].get("srm_p_value"),
                      "excluded_identities": ((obs["exposures"] or {}).get("payload") or {}).get("excluded_identities")}
        rows.append({
            "id": exp["id"], "name": exp["name"], "hypothesis": exp.get("hypothesis"), "flag": exp["feature"]["name"],
            "status": exp["status"], "started_at": exp.get("started_at"), "ended_at": exp.get("ended_at"),
            "variants": variants, "latest": latest, "decision": decision, "explanation": row["explanation"],
            "setup": row.get("setup", []),
            "open_proposal_id": awaiting["id"] if awaiting else None,
            "serving_source": serving_source,
            "last_proposal": {"id": last_p["id"], "status": last_p["status"], "recommendation": last_p["recommendation"],
                              "winner_key": last_p["winner_key"], "approver": _approver(last_p["id"]),
                              "verdict": last_p["verdict"],
                              "srm_p_value_when_decided": next((ev["value"] for ev in last_p["decision"]["evidence"]
                                                                if ev["field"] == "srm_p_value"), None),
                              "stopped_because": _stopped_because(last_p["id"]), "timeline": _timeline(last_p["id"]),
                              "undo": [{"step": c["step"], **c["undo"]} for c in last_p["planned_calls"] if c.get("undo")]}
            if last_p else None,
            "cleanup_pr": _cleanup_pr(last_p["id"]) if last_p else None,
            "next_refresh_at": row["next_refresh_at"],
            "final_pending_until": _final_pending_until(exp, obs, row["next_refresh_at"]),
            "simulated": exp["feature"]["name"] in SCENARIOS,
        })
    return {"env_key": s.env_key, "policy_hash": watcher.state["policy_hash"], "server_time": times.iso(times.now()),
            "experiments": rows}


@app.get("/api/experiments/{experiment_id}/observations")
async def observations(experiment_id: int):
    s = config.load()
    row = next((r for r in watcher.state["experiments"] if r["experiment"]["id"] == experiment_id), None)
    metric_id = row["decision"]["primary_metric_id"] if row else None
    out = []
    for o in store.observations(s.env_key, experiment_id):
        payload = (o["results"] or {}).get("payload")
        if payload is None:
            continue
        # The same primary metric the engine decided on, never whichever metric Flagsmith lists first.
        inf = _metric(o["results"], metric_id).get("inference") or {}

        def pick(field: str, inf=inf) -> dict:
            return {k: (v[field] if v else None) for k, v in inf.items()}

        out.append({"id": o["id"], "observed_at": o["observed_at"], "as_of": o["results_as_of"], "is_final": bool(o["is_final"]),
                    "chance_to_win": pick("chance_to_win"), "lift": pick("lift"), "ci_low": pick("ci_low"),
                    "ci_high": pick("ci_high"), "srm_p_value": payload.get("srm_p_value"),
                    "excluded_identities": ((o["exposures"] or {}).get("payload") or {}).get("excluded_identities"),
                    "source": RESULTS_SOURCE})
    return out


@app.get("/api/proposals/{proposal_id}")
async def proposal(proposal_id: int):
    p = store.proposal(proposal_id)
    if not p:
        raise HTTPException(404, "no such proposal")
    policy = load_compiled()
    log_rows = store.log_rows(proposal_id=proposal_id)
    pr = _cleanup_pr(proposal_id)
    calls = [dict(c, branch=pr_writer.branch_name(c["body"]["flag"], c["body"]["keep"], p["id"])) if c["step"] == "pr" else c
             for c in p["planned_calls"]]
    return {"id": p["id"], "experiment_id": p["experiment_id"], "verdict": p["verdict"],
            "recommendation": p["recommendation"], "winner_key": p["winner_key"], "fired_rule": p["decision"]["fired_rule"],
            "evidence": p["decision"]["evidence"], "checks": p["decision"].get("checks", []),
            "observation_id": p["observation_id"],
            "explanation": {"text": templates.explain(p["decision"])},
            "planned_calls": calls, "stopped_because": _stopped_because(proposal_id),
            "followups": [{"what": "final_refresh", "by": "watch loop", "when": next_allowed(store, p["env_key"],
                                                                                           p["experiment_id"]),
                           "calls": ["POST .../results/refresh/", "POST .../exposures/refresh/"],
                           "why": "Completing does not compute results; the next allowed refresh does (docs/SPIKE.md, "
                                  "finding 4)."}], "status": p["status"], "created_at": p["created_at"],
            "policy_hash": p["policy_hash"], "current_policy_hash": policy.digest(), "log": log_rows, "pr": pr,
            "as_of": (store.observation(p["observation_id"]) or {}).get("results_as_of"),
            "github": _github(p["id"])}


class Approval(BaseModel):
    approver: str = Field(min_length=1, max_length=40)
    reason: str | None = Field(default=None, max_length=200)


def approve_proposal(proposal_id: int, actor: str, payload: dict | None = None) -> tuple[bool, str]:
    """The one approval path, for the console button and a GitHub /approve comment alike."""
    p = store.proposal(proposal_id)
    if not p:
        return False, "no such proposal"
    actions = switch.read(config.load())
    if not actions.enabled:
        return False, f"GAVEL's actions are off in Flagsmith: {actions.detail}"
    # A failed or blocked run needs this fresh approval; nothing retries on its own.
    if not store.set_proposal_status(proposal_id, "approved", expect=("open", "failed")):
        return False, f"proposal is {store.proposal(proposal_id)['status']}, not open"
    store.log("approved", {"recommendation": p["recommendation"], "winner_key": p["winner_key"], **(payload or {})},
              actor=actor, proposal_id=proposal_id, env_key=p["env_key"], experiment_id=p["experiment_id"])

    async def run_then_refresh():
        await executor.execute(proposal_id)
        watcher.poke()

    _spawn(run_then_refresh())
    return True, "execution started"


def reject_proposal(proposal_id: int, actor: str, payload: dict | None = None) -> tuple[bool, str]:
    p = store.proposal(proposal_id)
    if not p:
        return False, "no such proposal"
    if not store.set_proposal_status(proposal_id, "rejected", expect=("open", "failed")):
        return False, "proposal is not open"
    store.log("rejected", payload or {}, actor=actor, proposal_id=proposal_id, env_key=p["env_key"],
              experiment_id=p["experiment_id"])
    return True, "rejected"


@app.post("/api/proposals/{proposal_id}/approve", status_code=202)
async def approve(proposal_id: int, body: Approval):
    if not store.proposal(proposal_id):
        raise HTTPException(404, "no such proposal")
    ok, message = approve_proposal(proposal_id, body.approver.strip())
    if not ok:
        return _error(409, "actions_off" if message.startswith("GAVEL's actions are off") else "not_open", message)
    return {"execution": "started"}


@app.post("/api/proposals/{proposal_id}/reject")
async def reject(proposal_id: int, body: Approval):
    if not store.proposal(proposal_id):
        raise HTTPException(404, "no such proposal")
    ok, message = reject_proposal(proposal_id, body.approver.strip(), {"reason": body.reason})
    if not ok:
        return _error(409, "not_open", message)
    return {"status": "rejected"}


@app.get("/api/log")
async def decision_log(after_seq: int = 0):
    return store.log_rows(env_key=config.load().env_key, after_seq=after_seq)


@app.get("/api/policy")
async def policy():
    p = load_compiled()
    return {"text": POLICY_MD.read_text(encoding="utf-8"), "compiled": p.model_dump(), "compiled_hash": p.digest()}


class FastForward(BaseModel):
    n: int = Field(default=400, ge=1, le=1000)


@app.post("/api/sim/{flag}/fast-forward")
async def fast_forward(flag: str, body: FastForward):
    if flag not in SCENARIOS:
        raise HTTPException(404, "no simulated scenario for this flag")
    s = config.load()
    return await asyncio.to_thread(simulator.send, s.api_url, s.env_key, flag, body.n, config.ROOT / "data")


@app.get("/api/sim/status")
async def sim_status():
    s = config.load()
    state = simulator.load_state(config.ROOT / "data", s.env_key)
    return {"label": simulator.LABEL, "scenarios": [
        {"flag": f, "title": sc["title"], "story": sc["story"], "identities_sent": state.get(f, {}).get("next_index", 0)}
        for f, sc in SCENARIOS.items()]}


if UI_DIST.exists():
    app.mount("/assets", StaticFiles(directory=UI_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    async def spa(path: str):
        f = (UI_DIST / path).resolve()
        inside = f.is_relative_to(UI_DIST.resolve())
        return FileResponse(f if path and inside and f.is_file() and Path(path).suffix else UI_DIST / "index.html")
