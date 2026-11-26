# 08 Build plan

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

The window runs 26 Nov 2026 08:00 IST to 29 Nov 2026 20:00 IST, with about 40 working hours. No code or commits before the owner confirms the window is open. Commit small and often during the window, because the history is the evidence. Nothing is pushed until the owner says so.

Every phase ends demoable. The hero moment is real (ugly but real) by the end of Phase 2.

## Phase 0: setup and seed (Day 1, 08:00 to 11:30)
- `git init`, MIT LICENSE, `.gitignore` (data/, .env, .venv, node_modules), `.env.example`, and a pre-commit check that rejects `.env` and strings matching `Api-Key [A-Za-z0-9]{20,}`.
- Skeletons for `pyproject.toml` (uv, Python 3.12) and `ui/` (Vite React TS). Use the image digests already recorded in 02-stack.md (Image pins).
- `docker-compose.yml`: Flagsmith (upstream services), MCP, and gavel-api.
- `scripts/bootstrap.py`, `scripts/seed.py` (CLI container for features, keyed variants and the weight restore; Admin API for the warehouse, metrics and experiments), `scripts/reset-demo.sh`, `scripts/setup.sh`, `Makefile` (`setup`, `reset`, `dev`, `test`, `policy`).
- Tune the seed rates until the four target states in 05-data-model.md hold.
- **Done when:** a fresh clone gives `make setup` and then `make reset`, which prints "hero take ready at HH:MM". The Flagsmith dashboard shows 4 running experiments with the target states, and three resets in a row give the same verdicts.
- **Verify:** run reset 3 times; read each experiment's results through MCP with a 10-line script.

## Phase 1: client, store and watch loop (Day 1, 12:00 to 18:00)
- `gavel/flagsmith/` (reads through MCP, writes through the Admin API, the refresh ledger), `gavel/store.py` with schema.sql, `gavel/watcher.py`, and `GET /health`, `GET /experiments`, `GET /experiments/{id}/observations`.
- TDD: `tests/test_flagsmith_client.py` written first.
- **Done when:** `curl /api/experiments` shows live observations for all 4, with a correct `next_refresh_at`, and restarting the process does not trigger an early refresh (the ledger survives).
- **Verify:** pytest, ruff; watch 2 refresh cycles in the log.

## Phase 2: policy engine, proposals, executor, bare hero (Day 1 evening to Day 2, 12:00)
- `policy/policy.md`, a hand-written first `policy.compiled.json` (the compiler comes in Phase 4), `gavel/policy/engine.py`, proposals, approve and reject, `gavel/executor.py` with intents and reconcile, `gavel/pr_writer.py` in local-git mode against a local demo-app clone, the minimal simulator with fast-forward, and a bare UI page with rows plus an approval card (unstyled).
- TDD: `tests/test_engine.py` fixtures first.
- **Done when:** on a fresh reset, fast-forward makes `checkout_cta` cross, Approve produces the rollout, complete, final-pending state and a local PR branch, and the decision log shows every row. `pricing_banner` shows `invalid` / `investigate` while above 95%. `onboarding_tooltip` shows `insufficient_data`. Killing the API between rollout and complete, then restarting, completes the sequence exactly once.
- **Verify:** pytest, the crash test by hand, and a full browser walk of journey steps 1 to 5.

## Phase 3: console UI (Day 2, 13:00 to 22:00)
- Run `impeccable` and `dataviz` first, and update 06-design-system.md.
- Build the console shell, rows, the two charts, the exposure, traffic-split and lifecycle bars, the approval card, the log drawer, the sim panel, and the error and empty states.
- **Done when:** every correct-render check in 06 passes at 1920x1080 and 1440x900, the console has no errors, and the Flagsmith-down error state is shown by stopping the container.
- **Verify:** screenshots in Chrome; walk the journey.

## Phase 4: model, PR to GitHub, policy beat (Day 3, 08:00 to 13:00)
- `gavel/policy/compiler.py` (Groq JSON Schema; 20-minute spike, falling back to the hand-written compiled policy), `gavel/narrator.py` (cache, then model, then template), and `GAVEL_LLM=off`.
- After the window is confirmed: create the public `gavel-demo-storefront` repo (owner approves first), set `DEMO_APP_REMOTE`, push and open a real PR.
- Policy edit beat: `make policy` recompiles, the diff is shown, apply, and the watcher re-evaluates.
- **Done when:** a real PR URL appears on approval. Editing max duration flips `search_ranking` to `stop_inconclusive`. With `GAVEL_LLM=off` every decision matches the model-on run.
- **Verify:** compare the two runs' decision logs.

## Phase 5: smoke test, docs (Day 3, 14:00 to 21:00)
- `tests/test_smoke.py` (marked `e2e`, needs the stack running), README (engineering:documentation), the final ADR-001, docs/DEMO.md (shot by shot), docs/HOW-IT-WORKS.md (2 to 3 plain lines per non-obvious component), and the manual-versus-GAVEL panel.
- Pre-demo passes in order: deslop, simplify, code-review. Thermo-nuclear review only if 12 hours or more remain.
- **Done when:** a fresh clone in a new folder reaches the console by following only the README.

## Phase 6: rehearse, record, submit (Day 4, 29 Nov, 08:00 to 18:00)
- 08:00 rehearsal run. 10:00 to 14:00 recording, by segment (see below). 14:00 to 17:00 editing. 17:00 submit. 18:00 to 20:00 is buffer.

## Testing (exactly three things)

1. `tests/test_engine.py`: fixtures from real spike payloads plus edited copies. One per verdict (`winning`, `losing`, `inconclusive`, `insufficient_data`, `invalid`), plus: SRM firing at 0.985 chance to win gives `invalid`; floors met but `inference` null gives `insufficient_data`; floors unmet but `inference` present (simulating a beta change) gives `insufficient_data`; conversions below 5 gives `insufficient_data`; SRM null below 100 identities is not invalid; a guardrail regression gives `rollback`; inconclusive past max duration gives `stop_inconclusive`; quarantine growth gives `invalid`.
2. `tests/test_flagsmith_client.py` (respx and a fake MCP session): `results: null`, `payload: null`, `is_final` true, 429 with Retry-After, 400 final, 403, 5xx, MCP `is_error`.
3. `tests/test_smoke.py`: against a seeded instance, the watch loop reaches a verdict for every experiment within one tick after reset.

## Recording plan and the memory decision

**Recommendation: record locally, in short segments, with everything else closed. Keep a cloud VM as a prepared fallback, not the plan.**

Why this is lower risk:
- The stack measured about 910 MB (API 520, task processor 240, Postgres 60, MCP 90). The jobs that died during the spike were Claude Code's own background shells, stopped by its low-memory reaper while Chrome held about 4 GB across tabs. Flagsmith did not run out of memory. While recording, Claude Code, VS Code and the extra Chrome tabs are closed.
- A VM adds a network path between the simulator, console and Flagsmith, secrets on a remote box, and an environment that has never been rehearsed, all at the moment where failure costs the most.
- Segments match the 5-minute refresh limit anyway: each hero take is reset, wait for "ready", then record about 60 s.

Setup: `%UserProfile%\.wslconfig` with `memory=4GB` and `swap=2GB` (caps WSL so Windows keeps headroom). One Chrome window with two tabs (console, GitHub). OBS at 1080p30.

Segments: (1) cold open and hero, (2) flip and PR, (3) SRM refusal, (4) insufficient data, (5) policy edit, (6) decision log and close. Reset between hero takes. Segments 3 to 6 need no reset.

Trigger to switch to the VM: in the 28 Nov dry run, free RAM below 1.5 GB during recording, or any container restart. The compose file is the same, so the move costs about 45 minutes.

## Decisions made (override if you disagree)

- No auth; a typed approver name goes into the log. Keeps the demo short. README says so.
- Only one open proposal per experiment, superseded when the recommendation changes. This avoids approving stale evidence.
- Refusals are logged but are never approvable. A refusal is not a choice the human gets to override in the console.
- Rollback and stop-inconclusive also open a cleanup PR (deleting the treatment branches). The flag debt is the same.
- The UI polls every 2 s instead of using websockets. It's simpler, and fast enough for R2.
- When MCP is down, there is no silent fallback to Admin API reads. The error state is honest and simple.
- The demo-app repo is named `gavel-demo-storefront`. Rename freely.

## Not yet

- Policy editing in the UI (V2; the file plus `make policy` is enough for the beat).
- Explanations through the model (V2; templates first).
- Multiple environments in one console, because the demo needs one.

## Progress (2026-11-18, built ahead of the window at the owner's request; nothing committed)

- Phase 0: done. `bash scripts/setup.sh` runs end to end; five resets gave the same four verdicts (checkout_cta 0.933 to 0.942, pricing_banner about 0.97 with SRM p below 1e-5, onboarding_tooltip n about 22, search_ranking about 0.50).
- Phase 1: done. 15 client tests; ledger survives restarts; reads only through MCP.
- Phase 2: done. 25 engine tests. Hero verified twice on the live stack (0.94 to 0.966 after +400, approve to rollout verified in 0.7 s, PR branch at 1.5 s). Crash after rollout and crash after the complete call (before it was logged) both reconciled to exactly one complete.
- Phase 3: done. Console checked in Chrome (Playwright) at 1920x1080 and 1440x900: loading, live, approval card, completed with final pending, final, Flagsmith-down error state. Console clean.
- Phase 4: compiler done (sentence parser, Groq JSON Schema path with cross-check, untested without a key). Policy edit beat verified live: max duration to 2 minutes raised stop_inconclusive on search_ranking; reverting superseded it. Real GitHub PR not done: needs the public demo-app repo (owner approval).
- Phase 4 (update): Groq tested with the owner's key. The compile cross-check agrees with the parser; explanations are guarded (exact template numbers) but one run still mislabelled a number, so the demo records with GAVEL_LLM=off (ADR-001).
- Phase 5: smoke test passes; README (with screenshot), HOW-IT-WORKS, DEMO.md (shot list and voice-over) and final ADR-001 written. Deslop and code-review done: 10 review findings fixed (superseded card, simulator key reuse, unverified steps counted as done, stale proposals on stopped experiments, failed executions shadowed by new proposals, refusal dedup across policy changes, chart metric, static-file path traversal, exposure source label, card showing live instead of approved numbers). Still for the owner: Groq account limits in ADR-001.

## Cut list (running)

(empty)

## Submission checklist

1. README complete, with no emoji, no em dashes and no self-assessment.
2. The video is 2 to 3 minutes, and the hero lands before 0:60.
3. `make setup` verified from a fresh clone.
4. `.env` not committed; secret scan clean.
5. LICENSE present.
6. The demo-app repo is public and the PR link works.
7. **Make the GAVEL repo public, or grant the judges access, before 29 Nov 20:00 IST. The owner does this; Claude will remind you explicitly.**
