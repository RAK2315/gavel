# How it works

Two or three plain lines per part that is not obvious from its name.

## The watch loop (`gavel/watcher.py`)
Every 5 seconds it asks Flagsmith's MCP server for the experiments in the demo environment. For each one it asks Flagsmith to recompute results if the refresh ledger allows it, then reads the fresh results and stores them exactly as returned. It then runs the policy engine and raises, keeps or replaces a proposal.

## The refresh ledger (`gavel/flagsmith/refresh.py`)
Flagsmith computes nothing until something calls `results/refresh/`, and it allows that once every 5 minutes per experiment. The ledger is a SQLite row per experiment that says when the next refresh is allowed, so GAVEL never gets a 429 by accident and still respects the limit after a restart. A 429 sets the next time from its `Retry-After`; a 400 "Results are final" marks the experiment as done.

## Knowing a read is fresh (`_computed` in the watcher)
After a refresh, GAVEL only stores results whose `as_of` is at or after Flagsmith's own `refresh_requested_at`. Both timestamps come from Flagsmith, so a laptop clock that differs from the container clock cannot make a stale snapshot look new. Final results are the exception: their `as_of` is the experiment's `ended_at`.

## The policy engine (`gavel/policy/engine.py`)
A pure function: it takes Flagsmith's latest numbers, the compiled policy and the current time, and returns a verdict with the rule that fired and the exact fields it read. It only compares numbers with thresholds and never calculates a statistic. The order matters: a broken traffic split (SRM) is checked before anything else, because it makes every other number untrustworthy, even a 98% chance to win.

## Insufficient data from the floors
Flagsmith documents minimums of 50 identities and 5 conversions per arm. The engine reads the raw counts (`variants[].n` and `.sum`) and refuses below them. A missing `inference` from Flagsmith only confirms that; if Flagsmith ever started returning numbers below the floors, the verdict would not change.

## The SRM check that can switch itself off
Creating an experiment resets the flag's default variant weights to 0, and Flagsmith's SRM check reads its expected split from those weights, so it quietly returns nothing (docs/SPIKE.md, finding 1). The seed script restores the weights with `flagsmith flag update --weight` after each start. Completing writes the rollout decision into the same weights, so final results never have an SRM value (finding 3). The engine treats "enough data but no SRM value" as a refusal in both cases, so the check being off can never look like a healthy split.

## The compiled policy (`policy/policy.md` to `policy.compiled.json`)
The policy is written as plain English sentences. `make policy` reads each threshold out of a fixed phrase ("below 0.001", "95% or higher"), quotes each sentence verbatim, shows the diff and asks before applying. A rule rephrased so the parser cannot find its number fails to compile and names the rule. The running system only reads the compiled JSON. There is no model anywhere (docs/ADR-001.md says why it was removed).

## The approval gate and the executor (`gavel/executor.py`)
A proposal stores its steps, and the card shows them before anyone approves: one Flagsmith call (`POST .../complete/` with the rollout decision, which serves the winner or control to every identity) and one git step (the cleanup change). Before every step the executor checks two things: the latest human decision on this proposal is an approval with nothing failed or blocked after it, and the Flagsmith flag `gavel_actions_enabled` reads on. Each step is logged as an intent before the call and as applied after it, then checked with a fresh read from Flagsmith. If anything stops a run, it stays stopped until a person approves again; nothing retries on its own.

## Crash safety (`Executor.reconcile`)
If GAVEL dies between two steps, the log has an intent with no applied row. On startup, reconcile asks Flagsmith whether that step actually happened (is the experiment completed, with this rollout decision?), logs what it found, and carries on from the first step not done. This only continues a run that was mid-flight when the process died; a run that failed or was blocked waits for a fresh approval. A second `complete/` returns 400, which counts as done only if Flagsmith says the experiment is completed. `tests/test_executor.py` covers both crash cases.

## The decision log (`gavel/schema.sql`)
An append-only SQLite table. Triggers reject any update or delete, and a proposal's evidence columns cannot change after it is created. A unique index allows only one open proposal per experiment.

## The cleanup PR (`gavel/pr_writer.py`)
The demo storefront marks each variant with `gavel:` comments. After a decision, GAVEL deletes the losing variant blocks and the flag lookup. Without `DEMO_APP_REMOTE` it runs no git at all: the diff is written to `data/cleanup-patches/` and labelled "not pushed". With it, GAVEL clones the demo repo (pushing `main` first if the repo is empty, so a PR has a base), commits the change on `gavel/<flag>-keep-<winner>-p<proposal>`, pushes it and runs `gh pr create`.

## Simulated traffic (`sim/simulator.py`)
Synthetic identities go through the real Flagsmith Python SDK, so Flagsmith buckets them and records exposures like real users. Conversion rates are applied as exact proportions per arm rather than coin flips, so every reset ends up in the same state. Everything it sends is labelled simulated in the console.

## Explanations (`gavel/policy/templates.py`)
The sentence on each verdict comes from a fixed template filled with the decision's own numbers. No model writes text anywhere in GAVEL.

## The off switch (`gavel/flagsmith/switch.py`)
GAVEL's own write power sits behind a Flagsmith flag, `gavel_actions_enabled`, in a separate environment called "gavel control". The executor reads it before every step and the approve endpoint reads it before accepting an approval, so turning it off in Flagsmith's dashboard stops a run at its next step and refuses new approvals. It fails closed: no control environment, Flagsmith unreachable or the flag missing all mean off. Each change is written to the decision log.

## The referee (`gavel/referee.py`)
A read-only MCP server with one tool, `evaluate`. Another agent (Claude Code, Cursor) calls it before ending an experiment and gets the same verdict, check trace and planned calls as the console. It never writes, and `may_ship` is always false: the caller must not complete the experiment itself, and acting needs a person approving in GAVEL. `skills/gavel-referee/SKILL.md` tells a coding agent to use it.

## Measured times (`_timeline` in `gavel/api.py`, `scripts/export_run.py`)
The done state shows the decision log's own timestamps for the run: approval, completion confirmed by reading Flagsmith back, cleanup diff written. The gaps are one recorded time minus another. `scripts/export_run.py <proposal>` writes the raw rows to `evidence/`.

## Check trace

Every decision now carries `checks`: one entry per policy check in the order the engine runs them (split, quarantine, floors, guardrails, primary, duration). Each is `ok`, `decided`, `unknown`, `skipped` or `not_reached`, with a one-line detail. The console draws it as "How GAVEL decided", so a reader sees what passed before the deciding check and what was never looked at.

## Setup check (`gavel/policy/setup_check.py`, `gavel/flagsmith/admin.py`)

Each tick GAVEL reads the flag's default variant weights through the Admin API. If an experiment is running at a 100% rollout and those weights are all 0, Flagsmith's split check cannot run, so the console names the cause and shows the exact `flagsmith flag update --weight` command that fixes it. GAVEL never runs it; for a partial rollout it offers no command, because that would change what everyone outside the experiment sees.

## Undo plan (`gavel/executor.py`, `undo_plan`)

Every planned step carries how a person reverses it: the weights command that serves the experiment's split again after `complete/`, and "close the PR without merging" for the cleanup. It is shown on the approval card before approving and on the done state after, and never run by GAVEL.

## Approving from GitHub (`gavel/github_approvals.py`)

A loop in gavel-api mirrors each open proposal as an issue on the demo repo, reads new comments every few seconds, and passes a `/approve` from a listed GitHub login to the same function the console button calls, so the off switch and the open-or-failed check apply unchanged. When the proposal settles it posts the result back and closes the issue. It uses the gh CLI and is off unless `GAVEL_GITHUB_APPROVERS` and `DEMO_APP_REMOTE` are set.

## Command line (`gavel/cli.py`)

A thin client of gavel-api: `status`, `explain`, `approve`, `log`. `--json` returns only the fields an agent needs, and `explain` exits 0, 10 or 20 for a ready proposal, a wait, or a refusal.

## Judge replay (`gavel/replay.py`, `scripts/record_replay.py`)

The recorder saves every gavel-api response the console reads, once with a proposal open and once after the real approval. The replay server serves those files with a "not live" label in the top bar; Approve switches to the recorded outcome and every other write is refused. Nothing in replay talks to Flagsmith or GitHub.
