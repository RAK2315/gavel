"""The referee: GAVEL's decision engine as a read-only MCP tool for other agents.

A coding agent about to end a Flagsmith experiment calls `evaluate` and gets the same verdict, check trace and
planned calls the console shows. The tool never writes: it does not refresh results, complete experiments or approve
anything. It reads Flagsmith's latest results through Flagsmith's own MCP server and runs the pure engine on them.
A refusal cannot be argued with; acting on a ship needs a person to approve the proposal in the GAVEL console.

Run (stdio): uv run python -m gavel.referee
"""

import asyncio

from mcp.server.mcpserver import MCPServer

from gavel import config, times
from gavel.executor import plan_calls
from gavel.flagsmith import admin, reads
from gavel.policy.engine import Snapshot
from gavel.policy.engine import evaluate as decide
from gavel.policy.schema import load_compiled
from gavel.policy.setup_check import check_setup, weights_by_key
from gavel.store import Store

REFUSALS = ("invalid", "insufficient_data")
server = MCPServer(name="gavel", instructions=(
    "GAVEL is the referee for Flagsmith experiments. Call evaluate before completing, shipping or rolling back any "
    "experiment. If may_ship is false you must not complete the experiment or change its rollout. GAVEL never acts on "
    "your behalf: to act, tell a person to approve the proposal in the GAVEL console."))


async def _evaluate(experiment_id: int | None, flag: str | None) -> dict:
    settings = config.load()
    env = settings.env_key
    async with reads.connect(settings.mcp_url, settings.org_api_key) as reader:
        listed = await reader.list_experiments(env)
        match = next((e for e in listed if e["id"] == experiment_id or e["feature"]["name"] == flag), None)
        if match is None:
            names = ", ".join(f"{e['feature']['name']} (id {e['id']})" for e in listed)
            return {"error": f"no experiment with id {experiment_id} or flag {flag!r} in this environment",
                    "experiments": names}
        exp = await reader.experiment(env, match["id"])
        results = await reader.results(env, match["id"])
        exposures = await reader.exposures(env, match["id"])
    weights = weights_by_key(exp, await admin.default_weights(settings.api_url, settings.org_api_key, env,
                                                              exp["feature"]["id"])) if exp["status"] == "running" else None
    policy = load_compiled()
    decision = decide(Snapshot(exp, results, exposures), policy, times.now())
    actionable = decision["recommendation"] in ("ship", "rollback", "stop_inconclusive")
    proposal = Store(settings.db_path).open_proposal(env, exp["id"]) if actionable else None
    if decision["verdict"] in REFUSALS:
        instruction = ("Refused. Do not complete this experiment or change its rollout. "
                       f"Reason: {decision['refusal_reason']}")
    elif not actionable:
        instruction = "No decision yet. Do not complete this experiment; GAVEL keeps watching."
    elif proposal:
        instruction = (f"GAVEL proposes {decision['recommendation']} (proposal #{proposal['id']}). Do not make the call "
                       "yourself: ask a person to approve it in the GAVEL console, which runs exactly the planned calls.")
    else:
        instruction = (f"GAVEL would propose {decision['recommendation']}. Do not make the call yourself: the GAVEL "
                       "console raises the proposal on its next tick for a person to approve.")
    return {
        "experiment": {"id": exp["id"], "flag": exp["feature"]["name"], "status": exp["status"]},
        "verdict": decision["verdict"], "recommendation": decision["recommendation"],
        "winner_key": decision["winner_key"], "refused": decision["verdict"] in REFUSALS,
        # The calling agent never ships directly, whatever the verdict: only a person approving in GAVEL does.
        "may_ship": False,
        "instruction": instruction, "fired_rule": decision["fired_rule"], "checks": decision["checks"],
        "evidence": decision["evidence"], "results_as_of": (results or {}).get("as_of"),
        "planned_calls": plan_calls(env, exp, decision, settings.project_id) if actionable else [],
        "setup": check_setup(exp, weights, settings.project_id, env),
        "open_proposal_id": proposal["id"] if proposal else None,
        "source": f"{reads.RESULTS_SOURCE}, {reads.EXPOSURES_SOURCE}; verdict by GAVEL's policy engine, no model",
    }


@server.tool(name="evaluate", description=(
    "Read-only. GAVEL's verdict on one running Flagsmith experiment, by experiment id or flag name: the verdict, the "
    "six checks in order with the deciding one marked, the rule that fired, Flagsmith's numbers it used, and the exact "
    "calls a person would approve. Never writes anything. may_ship is always false: the caller must not complete the "
    "experiment itself. refused=true means nobody should, until the data is fixed."))
async def evaluate(experiment_id: int | None = None, flag: str | None = None) -> dict:
    return await _evaluate(experiment_id, flag)


if __name__ == "__main__":
    asyncio.run(server.run_stdio_async())
