# GAVEL

An agent on call for every running Flagsmith experiment. The demo must show a healthy experiment crossing 95% chance to win, a human approving the exact planned calls, traffic flipping to 100% winner, completion, and a cleanup PR, all inside 60 seconds. It must also show GAVEL refusing an SRM-broken experiment that reads above 95%, and an underpowered one.

Status: public repo github.com/RAK2315/gavel (commits and pushes only on the owner's word). Real cleanup PR on github.com/RAK2315/gavel-demo-storefront; upstream issues Flagsmith/flagsmith#9128 and #9129 filed. Verified on Flagsmith 2.295.2: all five platform findings reproduced (docs/SPIKE.md, spike/repro/); ship path is one complete/ call with a rollout decision; failed runs need a fresh approval; kill switch gavel_actions_enabled enforced per step; referee MCP tool (gavel/referee.py); setup check for weights at 0 (gavel/policy/setup_check.py); undo plan on every step; approval from a GitHub issue comment (gavel/github_approvals.py, same gate); CLI (gavel/cli.py); judge replay (gavel/replay.py, make judge); no model anywhere (Groq removed, ADR-001). Not yet done: the manual-routine timing (owner), the video.

## Hard gates (read first)
- Commits and pushes only when the owner says so. Without DEMO_APP_REMOTE the cleanup step writes a patch file and runs no git; with it, it pushes to the public demo repo gavel-demo-storefront.
- The demo-app repo is created public, only after the window opens, and only with the owner's approval.
- Never compute a statistic. Every displayed number comes from Flagsmith and is labelled `flagsmith:get_experiment_results` (or `get_experiment_exposures`).
- No model anywhere in GAVEL. The decide, approve and execute path is plain code; the policy compiler is a sentence parser (ADR-001).
- Every write checks, before each step: a live human approval (the latest approval not followed by an error or block) and the Flagsmith flag gavel_actions_enabled (fail closed).
- Simulated traffic is visibly labelled at all times. If Flagsmith is unreachable, show an error state, never fallback numbers.
- Platform behaviours to respect: docs/SPIKE.md sections (a), (b), (c), and "Results lifecycle after completion".

## Stack (locked, see plan/02-stack.md; changes need a decision record and approval)
- Flagsmith self-hosted 2.295.2 (upstream compose, pinned by digest), flagsmith-mcp, @flagsmith/cli 2.0.0 (container)
- Python 3.12 via uv 0.13.4: FastAPI 0.162.5, uvicorn 0.54.0, pydantic 2.14.3, httpx 0.28.1, mcp 2.3.0 (with httpx2 2.16.2, its HTTP client), flagsmith 6.5.1; pytest 9.2.0, respx 0.23.1, ruff 0.17.5
- SQLite (stdlib)
- Node 24.16.0: React 19.3.1, Vite 8.3.8, TypeScript 5.9.3, @tanstack/react-query 5.107.1, d3-scale 4.0.3, d3-shape 3.2.1, Atkinson Hyperlegible Next and Mono via @fontsource
- git, gh 2.93.0 (only when DEMO_APP_REMOTE is set)

## Commands (on Windows without make, run the scripts directly: `bash scripts/setup.sh`, `bash scripts/reset-demo.sh`)
- install: `make setup`
- reset demo: `make reset` (prints "hero take ready at HH:MM")
- dev: `make dev` (gavel-api on :8010, ui on :5173)
- test: `uv run pytest -m "not e2e"`; smoke: `uv run pytest -m e2e`
- typecheck: `cd ui && npx tsc --noEmit`
- lint: `uv run ruff check .`
- policy: `make policy` (compile policy.md, show the diff, apply)

## Scope cut line
In: watch loop, policy engine and compiled policy, five verdicts, refusals, approval gate, executor with intents and reconcile, decision log, console with interval and chance-to-win charts, labelled simulator with fast-forward, cleanup PR, reset script, clean-clone setup. Out: hosting, auth, experiment creation, reweighting, local statistics. Cut order: PR writer, then policy-editing UI, then simulator polish. Never cut the refusals.

## Protected (never cut without asking)
- USP: GAVEL won't let you ship a winner Flagsmith's own data can't back. On Flagsmith 2.295 the completion dialog pre-selects the leading variant, and the SRM check returns null for an experiment set up the usual way, so nothing verifies the split that winner came from. GAVEL is that check: it refuses a 97% reading on a broken split, no model decides anything, and a named human approves the exact call before any write.
- Hero moment: an experiment's chance-to-beat-control crosses 95% live on screen. The agent raises an approval card showing the verdict, the lift with its credible interval, the exposure counts, and the exact API calls it intends to make. One click. Traffic visibly flips to 100% on the winning variant, the experiment closes, and a GitHub PR appears deleting the losing code branch.
- Showpiece: a policy engine that evaluates natural-language stopping rules against live Bayesian posterior state, with guardrails and an auditable decision record, and that is correct about *not* acting.

## Writing rules
Apply to code comments, docs, commit messages, PR descriptions, and user-facing copy.
- Never use em dashes. Use a comma, a colon, parentheses, or a plain hyphen.
- No ALL-CAPS in user-facing text or UI labels. Sentence case, always.
- No emoji unless asked.
- Plain, direct language. No marketing voice, no self-assessment ("why this wins"), and no invented statistics anywhere.
- Comments explain why, not what. Keep them to one line. No banner blocks or ASCII dividers.
- No decorative symbols in comments or copy.

## Code style
- Simple and boring over clever. The owner is a second-year CS student who must explain every part to judges. After each non-obvious component, add 2 to 3 plain lines to docs/HOW-IT-WORKS.md.
- Seams: only `gavel/flagsmith/` talks to Flagsmith; only `gavel/store.py` touches SQLite; `gavel/policy/engine.py` is pure (no I/O, `now` passed in); `gavel/referee.py` is read-only; the UI talks only to gavel-api.
- TDD on core logic only: `policy/engine.py`, `flagsmith/` client handling. Tests before implementation. Exactly four test files: test_engine, test_flagsmith_client, test_executor (approval gate, switch, reconcile, cleanup diff), test_smoke (e2e).
- Visuals follow plan/06-design-system.md. Never ship a framework-default look.

## Build rules
- MVP-first: something demoable at every point. The hero moment is real by the end of Phase 2.
- Phase done means: verification passes, status above updated, committed (only once the owner allows commits).
- Explicit owner requests are decisions: state the cost in one line, then build.
- Flag scope creep once, then do what was asked. Cut features go in the cut list in plan/08-build-plan.md.
- Never invent a requirement. If guessing, say so. State judgement calls in one line.
- UI: never claim it works without opening it (Chrome, or Playwright when Chrome is off). Check loading, empty, error and final-pending states at 1920x1080 and 1440x900.
- Docker runs only inside WSL: `wsl -d Ubuntu-24.04 -u root -- ...`, with a keep-alive session open.

## Skills: when to reach for what
Planning:
  /prototype        spike the riskiest unknown before committing to it
  /research         any API or SDK not used before; primary sources
  /domain-modeling  vocabulary changes go to CONTEXT.md
  /codebase-design  choosing module seams
Building:
  /tdd              engine and Flagsmith client only
  /diagnose         the moment something breaks
  /verify-this      evidence that something works
  /impeccable, dataviz   before any UI or chart code (Phase 3)
  /handoff          before context gets tight
Before the demo, in order:
  1. /deslop
  2. /simplify then /code-review

## Context and sessions
- One task per session. Past about 40% context, say so and suggest a fresh session.
- Before every /handoff: write down what was learned this session that is not yet written.
- No research tangents. Use the named files and sources.
