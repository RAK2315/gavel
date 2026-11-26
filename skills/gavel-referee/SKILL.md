---
name: gavel-referee
description: Use before completing, shipping, rolling back or changing the rollout of any Flagsmith experiment, including through `flagsmith api .../complete/`. Asks GAVEL's read-only referee for the verdict. A refusal means the experiment must not be ended; any action needs a person to approve it in GAVEL.
---

# Ask GAVEL before ending a Flagsmith experiment

GAVEL is the referee for Flagsmith experiments. Its verdict comes from Flagsmith's own numbers checked against a written stopping policy, by plain code. It is not your call to override it, and it is not your call to act on it.

## Before any of these

- `flagsmith api <...>/experiments/<id>/complete/` (with any `rollout_decision`)
- changing an experiment's rollout or the flag's variant weights
- telling a user an experiment "has a winner" or "is safe to ship"

call the `evaluate` tool on the `gavel` MCP server with the experiment's flag name or id.

## Then

1. If `refused` is true: do not complete the experiment or change its rollout. Tell the user why, quoting `instruction` and the deciding entry in `checks`. Do not suggest workarounds that bypass the check.
2. If `recommendation` is `wait`: there is no decision yet. Do not complete the experiment.
3. If `recommendation` is `ship`, `rollback` or `stop_inconclusive`: still do not make the call yourself. `may_ship` is always false for you. Tell the user that GAVEL has a proposal (`open_proposal_id`) and that a person approves it in the GAVEL console, which runs exactly the calls in `planned_calls`.

## Never

- Never apply the thresholds yourself, reread the statistics to reach your own verdict, or compute a statistic.
- Never call `complete/` because a chance to win "looks high enough". A 97% reading on a broken split is the case GAVEL exists to refuse.

## Setup

Add GAVEL's referee to your agent's MCP config (Claude Code: `.mcp.json` in the project):

```json
{
  "mcpServers": {
    "gavel": {
      "command": "uv",
      "args": ["run", "--project", "/path/to/gavel", "python", "-m", "gavel.referee"]
    }
  }
}
```

It reads the same `.env` as the GAVEL console and needs the Flagsmith stack running.
