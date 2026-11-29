# GAVEL

**GAVEL won't let you ship a winner Flagsmith's own data can't back.** It watches every running experiment, refuses the ones with a broken split or too little data, and ships a real winner only after a named person approves the exact call.

Built for Toggle Wars (WeMakeDevs x Flagsmith), Track 02: AI Agents and Feature Flags.

All traffic in the demo is simulated: synthetic identities sent through the official Flagsmith Python SDK. The console labels it as simulated on every screen. Every Flagsmith call is real.

![The GAVEL console: pricing_banner reads 97% chance to win, and GAVEL refuses it because Flagsmith's own split check fails](docs/img/console.png)

**Judges, try it without any setup:** `make judge` (or `bash scripts/judge.sh`) runs the unit tests and opens the console on a recorded real run. It needs only uv and Node: no Docker, no Flagsmith account, no keys. The top bar says "Replay of a recorded run: not live" the whole time. Every call GAVEL makes, and where its real response is recorded, is listed in [docs/VERIFICATION.md](docs/VERIFICATION.md).

**Runs on Flagsmith Cloud as well as self-hosted.** The same code ran against api.flagsmith.com: it refused the weights-at-0 experiment, the fix it showed brought the split check back, and an approved ship completed on Cloud, which then served the winner to 40 of 40 new identities ([docs/VERIFICATION.md, Flagsmith Cloud](docs/VERIFICATION.md#flagsmith-cloud)).

## The problem it catches

Flagsmith 2.295 ends an experiment with a rollout decision: control, a variant, or off. Its completion dialog pre-selects the leading variant ([PR #9021](https://github.com/Flagsmith/flagsmith/pull/9021)).

On the same release, Flagsmith's sample ratio mismatch (SRM) check, which is what tells you the traffic split is broken, returns no value for an experiment set up the usual way. Creating an experiment sets the flag's default variant weights to 0, and the check reads its expected split from those weights. In our reproduction an experiment read **97.06% chance to win with `srm_p_value: null`** and no warning ([docs/SPIKE.md](docs/SPIKE.md), finding 1). Flagsmith's own draft PR [#8798](https://github.com/Flagsmith/flagsmith/pull/8798), parked and unmerged, describes the same thing: "`srm_p_value` was `null` for every experiment".

So the leader gets pre-selected, and nothing has checked the split it came from.

GAVEL is that check and the decision around it:

- It **treats a missing SRM value as a refusal, never as a pass**, and its setup check reads the flag's default weights so it can say why: when they are 0, it names the cause and shows the one command that fixes it.
- `signup_form` is set up the usual way, weights left at 0. It reads 96.9% chance to win with `srm_p_value: null`. GAVEL refuses and shows `flagsmith flag update signup_form ... --weight three_fields=50 --yes`. Run once by hand, that command brought the check back (p = 0.80) and GAVEL then proposed the ship ([evidence/setup-fix-signup_form.md](evidence/setup-fix-signup_form.md)). GAVEL never runs the fix itself.
- `pricing_banner` reads 97% chance to win. Flagsmith's own SRM check gives p below 0.001, because the simulated control arm loses 35% of its exposure events. GAVEL refuses it, shows both numbers side by side, and offers no Approve button. A refusal is never a proposal.
- `onboarding_tooltip` has 44 simulated identities, below Flagsmith's documented floor of 50 per variation. GAVEL waits.
- `checkout_cta` crosses 95%. GAVEL proposes shipping `bold` and shows the one Flagsmith call it will make (`POST .../complete/` with `{"rollout_decision": "variant", "rollout_variant": <id>}`) and the cleanup change. A named person approves, the winner is served to every identity, and the losing code is deleted.
- `exit_popup` is losing: every variant is at or below 5% chance to beat control. GAVEL proposes rolling back to control.
- `search_ranking` has no real effect and stays inconclusive until the policy's maximum duration says stop.

Every number on screen is labelled with the Flagsmith call it came from (`flagsmith:get_experiment_results`, `flagsmith:get_experiment_exposures`, `flagsmith:get_experiment`) and its `as_of` time. GAVEL computes no statistics.

## No model decides anything. That is the design.

There is no model anywhere in GAVEL: not in the decision, not in the approval, not in the execution, not at setup. The stopping policy is plain English (`policy/policy.md`), compiled once by a sentence parser into thresholds, with the diff shown to a person before it applies. A pure function compares Flagsmith's numbers against those thresholds, in a fixed order, and the console shows every check it ran.

Flagsmith's Principal PM puts the sponsor's position plainly: "Agent-proposed, human-approved should be your default." ([Flagsmith blog](https://www.flagsmith.com/blog/feature-flags-ai)). GAVEL proposes, a named person approves the exact call, and nothing else can make it act.

Where the AI agents come in: **GAVEL is the part of an AI agent that is allowed to say no.** Its engine is also a read-only MCP tool, `evaluate` (`gavel/referee.py`), with a short skill (`skills/gavel-referee/SKILL.md`). A coding agent asked to "ship pricing_banner, it's at 97%" calls GAVEL first and gets the refusal. It is never allowed to make the call itself. One recorded run, with Claude Code, is in [evidence/referee-run/](evidence/referee-run/README.md).

## What GAVEL does on its own, and where it stops to ask

| On its own, no person needed | Stops and asks a named person |
|---|---|
| Reads every running experiment's results through Flagsmith's MCP server | Completing an experiment with a rollout decision (the one Flagsmith write it can make) |
| Evaluates the policy and records every check it ran | Opening the cleanup PR that deletes the losing code |
| Refuses: a broken or missing SRM check, too few exposures, results not yet final | Retrying a run that failed: it needs a fresh approval, never an automatic retry |
| Spots setup traps (default weights at 0) and shows the fix | Running that fix: changing weights is a person's call, so GAVEL only shows the command |
| Plans the exact calls, and how to reverse each one, and posts them to a GitHub issue | Turning actions back on: only a person can flip `gavel_actions_enabled` |

A refusal never asks anyone anything: there is no Approve button for it.

## Approve where you already work: GitHub

Every proposal is also opened as an issue on the demo repo, with the verdict, Flagsmith's numbers, the exact calls in order, and how to reverse each one. A `/approve` comment from a GitHub login in `GAVEL_GITHUB_APPROVERS` goes through the same gate as the console's button (the off switch included), and the decision log records that GitHub login, which GitHub has verified, instead of a typed name. `/reject <reason>` rejects. GAVEL ignores commands from anyone else and says so, posts the outcome back with the measured time and the PR link, and closes the issue.

One real run: [issue #4](https://github.com/RAK2315/gavel-demo-storefront/issues/4) was approved by comment, and GAVEL opened [PR #5](https://github.com/RAK2315/gavel-demo-storefront/pull/5) ([evidence/run-checkout_cta-p6.md](evidence/run-checkout_cta-p6.md)).

## A command line for people and agents

```
uv run python -m gavel.cli status                   # one line per experiment
uv run python -m gavel.cli explain signup_form      # checks, setup check, planned calls and their undo
uv run python -m gavel.cli approve 6 --as "Sam"     # the console's approval, from a terminal
uv run python -m gavel.cli --json explain checkout_cta
```

`--json` prints only the fields an agent needs. `explain` exits 0 when a proposal is ready for a person, 10 when GAVEL is waiting, and 20 when it refused, so a script or CI job can branch on it. The CLI talks only to gavel-api, like the console.

## The human's off switch

GAVEL's write power sits behind a Flagsmith flag, `gavel_actions_enabled`, in its own environment ("gavel control"). Turn it off in Flagsmith's dashboard and:

- the console's Approve button locks;
- the approve endpoint refuses (`409 actions_off`);
- a run in progress stops at its next step.

The executor reads the flag before every step and fails closed: if the flag cannot be read, actions are off. Each change is written to the decision log. On self-hosted Flagsmith, role-based access is not available (it needs Scale-Up or Enterprise), so this flag, plus an executor that can make exactly one kind of Flagsmith write (`complete/`, tested in `tests/test_executor.py`), is how a person limits what the agent can do.

## Measured, not estimated

Two real runs, one per approval path, exported from the decision log:

| Step | Console approval ([p4](evidence/run-checkout_cta-p4.md)) | GitHub comment approval ([p6](evidence/run-checkout_cta-p6.md)) |
|---|---|---|
| A person approves | 0 | 0 |
| Experiment closed in Flagsmith and the winner served to everyone, confirmed by reading it back | +0.621 s | +2.086 s |
| Cleanup branch pushed and the PR opened on GitHub | +7.914 s ([#2](https://github.com/RAK2315/gavel-demo-storefront/pull/2)) | +11.095 s ([#5](https://github.com/RAK2315/gavel-demo-storefront/pull/5)) |

Each column is one run (n = 1), not an average.

Doing it by hand is the ten-step routine in `docs/DEMO.md`: refresh, wait out the 5-minute limit, read and judge the numbers, check the split, complete with a decision, come back for the final refresh, and delete the dead code. One timed manual run will be added here as n = 1; no estimate is given until then. Every other number in this repo is listed with its source in [docs/MEASUREMENTS.md](docs/MEASUREMENTS.md).

## Prior art, and what is different

- **GrowthBook** publishes agent skills that cover the same sequence: `experiment-analyze` checks SRM first and warns on low power, `experiment-stop` declares a winner and rolls it out after confirmation, and `flag-cleanup` removes the flag ([growthbook/skills](https://github.com/growthbook/skills)).
  - Their flow is a chat model following a playbook when someone asks, with the thresholds written as advisory prose.
  - GAVEL watches without being asked, compiles its policy once with a diff a person approves, evaluates it with plain code, and makes a refusal a verdict that cannot be approved.
- **Guardian** (Toggle Wars, Track 03) already refuses a promotion on Flagsmith's own `srm_p_value` ([Shubhamver45/Flagsmit](https://github.com/Shubhamver45/Flagsmit)).
  - It moves one rollout percentage in stages.
  - It never picks a variant of a multivariate experiment, completes an experiment or touches code.

## Platform findings (observed on Flagsmith 2.295.2)

Each has a reproduction script in `spike/repro/` and the log of the run in `spike/repro/logs/`. They are described as observed, with no claim about intent. Full write-up: [docs/SPIKE.md](docs/SPIKE.md).

1. **Creating an experiment sets the flag's default variant weights to 0, and `srm_p_value` is then null.** Writing the weights back after start (with `flagsmith flag update --weight` or a `PUT` to the feature state) brings the check back. GAVEL's setup check spots it and shows that command; the seed applies it to every demo experiment except `signup_form`. Described in Flagsmith's parked draft PR #8798.
2. **`complete/` requires a rollout decision and writes it to the flag's environment default.** Without a body it returns 400 `{"rollout_decision":["This field is required."]}`. With a `variant` decision every new identity is served the winner and the rollout override is removed. GAVEL's ship is this one call.
3. **Final results after completion read `srm_p_value: null`, even when the weights were restored during the run.** The rollout decision rewrites the defaults (100/0, or 0/0 for control), and the final computation reads them. Seen in four runs. Filed as [#9128](https://github.com/Flagsmith/flagsmith/issues/9128) (with finding 1). #8798's approach, which reads the rollout override, would not cover it, because completion removes the override.
4. **Completing does not compute results.** The last running snapshot stays, with `is_final: false`, until the next refresh the 5-minute limit allows. Flagsmith's docs say "Results are frozen as final" on ending an experiment. Filed as [#9129](https://github.com/Flagsmith/flagsmith/issues/9129). GAVEL requests that refresh itself.
5. **Writing the weights back also changes what identities outside a partial rollout are served.** With a 50% rollout, non-cohort identities get the variants instead of control. GAVEL only does it for 100% rollouts.

The 5-minute refresh limit itself is documented ("Results are computed on demand ... at most once every 5 minutes", [Analyse an experiment](https://docs.flagsmith.com/experimentation/analyse-an-experiment)). GAVEL's watch loop is what requests the refresh, once per experiment, each time it is allowed.

## How Flagsmith is used

| Surface | What GAVEL uses it for | Code |
|---|---|---|
| MCP server | Every read: `list_experiments`, `get_experiment`, `get_experiment_results`, `get_experiment_exposures` | `gavel/flagsmith/reads.py` |
| Admin API | Every write: `results/refresh/`, `exposures/refresh/`, and `complete/` with a rollout decision; one read, the flag's default weights, for the setup check | `gavel/flagsmith/writes.py`, `gavel/flagsmith/admin.py` |
| CLI | Seeding: flags, keyed variants, the default-weight restore, the off-switch flag; and the exact fix command the setup check shows | `scripts/seed.py`, `gavel/policy/setup_check.py` |
| Python SDK | Simulated traffic: identity flags, exposures, conversions | `sim/simulator.py` |
| A feature flag | `gavel_actions_enabled`: GAVEL's own off switch, read before every step | `gavel/flagsmith/switch.py` |

**Why reads go through MCP when Flagsmith's agent prompt says not to use it.** Flagsmith's coding-agent setup page says "Don't use the Flagsmith MCP server: it can't start experiments." ([docs](https://docs.flagsmith.com/experimentation/set-up-with-a-coding-agent)). GAVEL never starts an experiment. The MCP server has every read GAVEL needs and none of the lifecycle writes, so GAVEL reads through MCP and switches to the Admin API exactly where the MCP server's tools stop.

## Setup

Needs Docker with compose, [uv](https://docs.astral.sh/uv/), Node 24, bash and GNU make. The stack used 1408 MiB across its four containers in one measurement (docs/MEASUREMENTS.md).

```
git clone https://github.com/RAK2315/gavel.git && cd gavel
make setup
make dev
```

Open http://localhost:5173.

`make setup` does the following, and is safe to re-run:
- starts Flagsmith 2.295.2 and its MCP server from `docker-compose.yml` (images pinned by digest);
- installs dependencies;
- creates an admin user, organisation, project and Organisation API key (written to `.env`, which is not committed);
- seeds the demo, including the "gavel control" environment with `gavel_actions_enabled` on.

On Windows with Docker inside WSL:
- Set `DOCKER_CMD=wsl -d Ubuntu-24.04 -u root -- docker` in `.env` and run the scripts from Git Bash.
- Keep a WSL session open (`wsl -d Ubuntu-24.04 -u root -- sleep infinity`), or WSL stops the containers when idle.
- `make dev` has no Windows equivalent. Run `uv run uvicorn gavel.api:app --port 8010` and open http://localhost:8010, which serves the built console.

| Command | What it does |
|---|---|
| `make reset` | Recreates the six experiments from scratch and prints `hero take ready at HH:MM:SS` (Flagsmith's next allowed refresh). gavel-api can stay running. |
| `make dev` | gavel-api on :8010 and the console on :5173 |
| `make policy` | Compiles `policy/policy.md`, shows the diff, applies on confirmation |
| `make test` | Engine, Flagsmith client and executor tests (no stack needed) |
| `make smoke` | End to end against the running stack (reseeds the demo) |
| `uv run python scripts/actions_switch.py off` | The same as turning `gavel_actions_enabled` off in the dashboard |
| `uv run python -m gavel.referee` | The read-only referee MCP server, over stdio |
| `make judge` | Unit tests, then the console on a recorded real run (no Docker, no keys) |
| `uv run python -m gavel.cli status` | The command line (see above) |

To demo the hero moment: `make reset`, wait for the printed time, click "+400" next to `checkout_cta` in the simulated traffic panel shortly before it, and the next refresh crosses 95%.

## How it works

```mermaid
flowchart LR
  UI[Console, React] -- poll 2 s --> API[gavel-api, FastAPI]
  API --> W[Watch loop]
  W -- reads --> MCP[Flagsmith MCP server]
  W -- results/refresh, exposures/refresh --> FS[Flagsmith Admin API]
  W --> ENG[Policy engine, pure]
  API --> EX[Executor]
  EX -- reads gavel_actions_enabled before every step --> FS
  EX -- complete with rollout decision --> FS
  EX --> PR[Cleanup diff or PR]
  GH[GitHub issue: /approve comment] -- same gate --> API
  W -- default weights, for the setup check --> FS
  W --> DB[(SQLite: observations, proposals, append-only log)]
  EX --> DB
  REF[Referee MCP tool, read-only] -- reads --> MCP
  REF --> ENG
  SEED[make reset: Flagsmith CLI and Admin API] --> FS
  SIM[Simulated traffic, Flagsmith Python SDK] --> FS
```

- **The engine checks in a fixed order:** broken split (SRM p below 0.001, or quarantine growth), then the documented data floors, then a split that cannot be checked (no SRM value), then guardrail metrics, then the ship and roll-back thresholds, then maximum duration. Refusals are logged but are never approvable.
- **Nothing writes without a live approval.** Before every step the executor checks that the latest human decision on the proposal is an approval with no failure or block after it, and that `gavel_actions_enabled` is on. A run that fails or is blocked stays stopped until a person approves again.
- **The executor is crash-safe.** It logs each call's intent before making it and logs it applied after, then verifies with a fresh read. On restart it reconciles a run that was mid-flight against Flagsmith's real state and finishes it exactly once.

More detail per component: `docs/HOW-IT-WORKS.md`. Decision record: `docs/ADR-001.md`.

## Scope and honest limits

- Traffic is simulated. Conversion rates are fixed per arm, so every reset reaches the same verdicts, but Flagsmith buckets identities by hash and the per-arm counts differ between resets. One reset produced a split that failed Flagsmith's own SRM check; GAVEL refused it (docs/SPIKE.md).
- No authentication on the console. Anyone with it can approve; the typed approver name is recorded in the append-only decision log. The GitHub path is the one with a verified identity: only listed GitHub logins can approve there.
- One environment at a time, the demo one. GAVEL does not create experiments or reweight them mid-run.
- Without `DEMO_APP_REMOTE` the cleanup step runs no git: it writes the diff to `data/cleanup-patches/` and the console labels it "not pushed". With it set, GAVEL clones the demo repo, pushes a branch and `gh pr create` opens a real PR.
- Tested against self-hosted Flagsmith 2.295.2, and once end to end on Flagsmith Cloud (free plan). Experimentation is beta; the behaviours above may change in later releases.

## Tests

- `tests/test_engine.py`: every verdict and refusal, using Flagsmith results payloads plus edited copies. The edits cover SRM at 98.5% chance to win, floors met with no inference, inference present below the floors, guardrail regression, maximum duration, quarantine, and final results without SRM. Exposures in the fixtures are a minimal synthetic copy.
- `tests/test_flagsmith_client.py`: null results, computing results, final results, 429 with `Retry-After`, 400 final, 403, 5xx, the rollout decision body, MCP tool errors, and the refresh ledger surviving a restart.
- `tests/test_executor.py`:
  - no write without a live approval;
  - a failed run is not retried at restart;
  - the off switch blocks before the first write, and a mid-run flip stops at the next step;
  - reconcile finishes exactly once after a crash, in both crash positions;
  - the cleanup diff deletes exactly the losing code;
  - local mode runs no git;
  - every planned step carries how to reverse it, and no command is guessed without the experiment's split;
  - GitHub approval: one issue per proposal showing the exact calls, only listed logins can approve, a command is acted on once, settled proposals are reported and closed, and it is off without an approver list.
- `tests/test_engine.py` also covers the setup check: weights at 0 with the exact fix, no fix offered for a partial rollout, quiet when the weights match or cannot be read, final results, a missing primary metric.
- `tests/test_smoke.py` (end to end, on the real stack): reset, one watch tick reaches the expected verdict for all six experiments and the setup check names the fix for `signup_form`, then a real approved rollback is completed and read back from Flagsmith.

## License

MIT
