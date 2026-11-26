# 02 Stack

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

Principle: boring everywhere except where the hero moment and the showpiece live. All versions were checked against the package registries on 16 Nov 2026, using `pip index versions` (PyPI) and `npm view` (npm). Image digests were pinned on 18 Nov (see Image pins).

## Requirements (from 01-hero.md)

- R1: one refresh per experiment per 300 s, honoured client-side; Retry-After respected.
- R2: verdict on screen within 3 s of a refresh.
- R3: approve to rollout under 1.5 s.
- R4: 400 simulated identities in under 10 s through an SDK that sends experimentation events.
- R5: zero model calls on the decision and execute path; an explanation fallback that never errors.
- R6: whole stack under about 2 GB RAM; `docker compose up` plus one command from a clean clone.
- R7: the builder (second-year CS student) can explain every layer to judges.
- R8: cover all three Track 02 surfaces for real: CLI, API, MCP.

## Decision records

### Flagsmith instance: self-hosted, upstream compose, `flagsmith/flagsmith` image (commit 579a8c31 at spike time)
- Requirement: R6, R8, and a warehouse with no plan gate.
- Candidates: self-hosted with Flagsmith's own Postgres as the warehouse; Flagsmith Cloud free plan.
- Chosen because: proven end to end in the spike (events, refresh, SRM, quarantine, complete, rollout). Cloud's managed warehouse availability on the free plan is not stated in the docs, and bringing your own warehouse on Cloud needs Scale-Up or Enterprise.
- Gives us: full control, reset at will, no shared-tenant rate limits.
- Costs us: about 820 MB RAM; three platform gotchas handled in the seed script (docs/SPIKE.md).
- Verified: https://docs.flagsmith.com/experimentation/connect-a-warehouse, 2026-11-16. Spike: passed.
- Detail in docs/ADR-001.md.

### Control plane: MCP for reads, Admin API for writes, CLI for seeding
- Requirement: R8, R1, R3.
- Candidates: MCP only; Admin API only; CLI only; split.
- Chosen because: Flagsmith deliberately leaves `start`, `complete`, `rollout` and `refresh` out of the MCP server, so MCP-only cannot act. The Admin API alone works but ignores the sponsor's agent interface. The CLI is the cleanest way to create keyed variants and to restore default weights (gotcha c).
- Verified: MCP spike 2026-11-16 (`flagsmith/flagsmith-mcp:latest`, 54 tools, reads 200 to 430 ms); CLI spike 2026-11-16 (`@flagsmith/cli` 2.0.0).
- Detail in docs/ADR-001.md.

### Backend: Python 3.12, FastAPI 0.162.5, uvicorn 0.54.0, pydantic 2.14.3, httpx 0.28.1
- Requirement: R7, R2, R3.
- Candidates: FastAPI; Node with Hono; Django.
- Scores: FastAPI fits best, because the spike code is already Python and pydantic models double as the API contract. Node would need the Node SDK's event path re-proved. Django is too heavy.
- Chosen because: the user picked Python, the spike proved the Python SDK (6.5.1), and pytest fixtures are readable for the showpiece.
- Costs us: two languages in the repo.
- Local Python is 3.10.11. Use `uv` 0.13.4 to install and pin 3.12, so the user's global Python is untouched.

### Background work: one asyncio task in the FastAPI process (the watch loop)
- Candidates: asyncio task in-process; Celery or RQ with Redis; a separate worker process.
- Chosen because: 4 experiments, 1 tick per 5 s, and no fan-out. A queue would add a service and RAM for nothing.
- Costs us: a crash stops the loop. Mitigated by reconcile on startup (executor intents).

### Store: SQLite (stdlib `sqlite3`), one file `data/gavel.db`
- Candidates: SQLite; Flagsmith's Postgres (a separate DB); JSON files.
- Chosen because: single process, append-only log enforced with triggers, zero setup, and trivial to inspect in front of judges.
- Costs us: single-writer, which is fine at this scale.

### Flagsmith SDK for the simulator: `flagsmith` (Python) 6.5.1
- Requirement: R4. Must be 6.3.0 or later for events. Spike sent 600 identities fine.

### MCP client: `mcp` 2.3.0 (streamable HTTP)
- Gotcha: the 2.x API is `streamable_http_client(url, http_client=httpx2.AsyncClient(headers=...))`; tool fields are snake_case (`input_schema`, `is_error`). The parameter name is `environment_api_key`.

### Flagsmith CLI: `@flagsmith/cli` 2.0.0, run from the `ghcr.io/flagsmith/flagsmith-cli` container in the seed script
- Chosen because: the Windows binary is blocked by the OS on the dev machine, and a container runs the same everywhere. It needs `FLAGSMITH_API_URL` (host only) and the host-scoped key variable.
- Verified 2026-11-18: `ghcr.io/flagsmith/flagsmith-cli:2.0.0` exists (there is no `v2.0.0` tag and no Docker Hub image), and `docker run --rm ... --version` prints `flagsmith version v2.0.0`. Fallback: the Linux binary from the npm package, already proven in WSL.

### LLM: Groq, model `openai/gpt-oss-20b`, SDK `groq` 1.7.0
- Requirement: R5.
- Candidates: Groq free tier (user's account); Anthropic API; none.
- Chosen because: the user has a free Groq account. gpt-oss-20b supports JSON Schema mode for compiling the policy. It is used only at setup time (policy compile) and for cached explanations with a template fallback.
- Limits: the published pages conflict (8K vs 250K TPM). The authoritative figures are on the user's https://console.groq.com/settings/limits page; the user records them in ADR-001. Worst case is about 50 explanation calls an hour.
- Verified: https://console.groq.com/docs/model/openai/gpt-oss-20b, https://console.groq.com/docs/rate-limits, 2026-11-16.
- `GAVEL_LLM=off` runs with zero model calls.

### Frontend: React 19.3.1, Vite 8.3.8, TypeScript 5.9.3, @tanstack/react-query 5.107.1
- Candidates: React with Vite; Next.js; SvelteKit.
- Chosen because: a single-page console with no SSR needs. React Query polling every 2 s meets R2 without websockets.
- TypeScript 5.9.3, not 7.0.2: TS 7 is the new native compiler, and tooling compatibility is not worth the risk on a 3.5 day build.

### Charts: d3-scale 4.0.3 and d3-shape 3.2.1, rendered as React SVG
- Candidates: hand SVG with d3 scales; Observable Plot 0.6.19; Recharts.
- Chosen because: two small custom charts (an interval chart against zero, and chance to win over time with a threshold line). Full control of every mark, and each line of code is explainable. Recharts' defaults look like every dashboard.

### Styling: plain CSS with custom properties (tokens in `ui/src/styles/tokens.css`)
- Candidates: plain CSS; Tailwind 4.3.5; a component kit.
- Chosen because: a dense console with a dozen components. No kit defaults to fight.

### Fonts: Atkinson Hyperlegible Next and Atkinson Hyperlegible Mono via @fontsource 5.3.0 (self-hosted)
- Chosen because: designed for legibility (0/O, 1/l/I and rn/m are distinct), which suits numbers read under pressure, and it avoids the default look the owner rejected. Self-hosting needs no network during recording.
- Changed from IBM Plex on 2026-11-23 at the owner's request.

### Cleanup PR: `git` CLI plus `gh` 2.93.0, through subprocess
- Local first: branch, commit and diff against a local clone of the demo app, with a rendered PR body and no network. `gh pr create` runs only when `DEMO_APP_REMOTE` is set, after the window opens and the public repo exists.

### Tests: pytest 9.2.0, respx 0.23.1
- Exactly three things, as specified in 08-build-plan.md.

### Lint and typecheck: ruff 0.17.5 (PyPI, 2026-11-18), `tsc --noEmit`

## Image pins (recorded 2026-11-18)

These are the exact images the spike ran against. The compose file references them by digest, and nothing is pulled by tag during the window.

| Image | Readable tag | Digest |
|---|---|---|
| `docker.flagsmith.com/flagsmith/flagsmith` | `2.291.0` (revision `579a8c31`, built 2026-11-13) | `sha256:1bf1653f69acac1fc44e06da986f107845e0909dd81601e2a9f16c277056ac1d` |
| `flagsmith/flagsmith-mcp` | `latest` at spike time | `sha256:38f91af3c006e5790cfb697086753743d7ad00065a65d55a7680feb43a79b59d` |
| `ghcr.io/flagsmith/flagsmith-cli` | `2.0.0` | `sha256:405f38b7517c56811055bc45fe3e8d6fd36ba25963e76fbcbe1dbdc955120a32` |
| `postgres` | `15.5-alpine` | `sha256:934be6ae0a5bce0f607a5edc437e6bd606c074e595c28d4897845d6502823104` |

All four digests resolve with `docker manifest inspect`, so a fresh clone can pull them.

## Compatibility matrix

| Pair | Status |
|---|---|
| Python 3.12 with FastAPI 0.162.5 / pydantic 2.14.3 | supported |
| `flagsmith` 6.5.1 with server at 579a8c31 | proven in spike |
| `mcp` 2.3.0 with `flagsmith-mcp:latest` | proven in spike |
| CLI 2.0.0 with server at 579a8c31 | proven (create, variant add, weight update) |
| React 19.3.1 with Vite 8.3.8 and plugin-react 6.3.0 | check on scaffold day |
| TypeScript 5.9.3 with Vite 8 | check on scaffold day |
| Node 24.16.0 with Vite 8 | supported |

## Spikes

Flagsmith Experimentation end to end, MCP reads, and CLI writes: all passed (docs/SPIKE.md). The Groq JSON Schema compile is not spiked: there is no key in the session. Spike it in Phase 4 with a 20-minute time box, and if it fails, fall back to hand-writing `policy.compiled.json`.

## Capability exploitation map

| Tool | Strongest capabilities | Used for | Deliberately not used |
|---|---|---|---|
| Flagsmith Experimentation | Lift, interval, chance to win, SRM, quarantine, floors | Every verdict input | Mid-run reweighting (trips SRM; brief rejects bandits) |
| Flagsmith MCP | Typed experiment read tools | All reads in the watch loop | `create_experiment` (setup half, out of scope) |
| Admin API | Lifecycle and rollout writes, refresh | Executor, refresh scheduler | Change requests, release pipelines (Enterprise) |
| Flagsmith CLI | Keyed variants, weight updates, `--json` output | Seed and reset, SRM default-weight restore | Interactive login (no keychain in containers) |
| Python SDK | Deterministic bucketing, buffered events | Simulator | Local evaluation mode (not needed) |
| Groq gpt-oss-20b | JSON Schema mode, speed | Policy compile, explanations | Tool use (the model never acts) |
| React Query | Polling, cache, stale state | 2 s console refresh | Optimistic updates on approval (the log must show the real result) |
| SQLite | Triggers, single file | Append-only decision log | Anything multi-writer |

## Judge-ready justifications

- **Why self-hosted over Cloud?** Experimentation is beta, and Cloud's managed warehouse on the free plan is undocumented. Self-hosted had no plan gate, and we could prove the whole loop on day one. It also lets anyone reproduce the demo from a clean clone.
- **Why MCP and the Admin API and the CLI?** Flagsmith's MCP server deliberately leaves the lifecycle writes out, so the agent reads through MCP and writes through the Admin API. The CLI seeds the demo, because it is the cleanest way to create keyed variants and fix the default weights.
- **Why no local statistics?** Flagsmith's numbers are the product's input. If GAVEL computed its own, Flagsmith would be reduced to a config store. The engine only compares Flagsmith's numbers with thresholds.
- **Why Groq, and why off the critical path?** A free, fast model is enough to translate a policy file and write a sentence. Decisions are deterministic code, so the demo runs identically with the model switched off.
- **Why SQLite and an in-process loop?** Four experiments with one refresh every five minutes is a tiny workload. One process and one file is something a single person can debug at 3am.

## Locked stack

- Flagsmith self-hosted (upstream compose), `flagsmith/flagsmith` 2.291.0 pinned to digest (see Image pins)
- `flagsmith/flagsmith-mcp` pinned to digest
- `@flagsmith/cli` 2.0.0 via `ghcr.io/flagsmith/flagsmith-cli:2.0.0`, pinned to digest
- Python 3.12 (uv 0.13.4), FastAPI 0.162.5, uvicorn 0.54.0, pydantic 2.14.3, httpx 0.28.1, mcp 2.3.0, flagsmith 6.5.1, groq 1.7.0
- pytest 9.2.0, respx 0.23.1, ruff 0.17.5
- SQLite (stdlib)
- Node 24.16.0, React 19.3.1, Vite 8.3.8, @vitejs/plugin-react 6.3.0, TypeScript 5.9.3, @tanstack/react-query 5.107.1, d3-scale 4.0.3, d3-shape 3.2.1, @fontsource Atkinson Hyperlegible Next and Mono 5.3.0
- git 2.54, gh 2.93.0
- Groq `openai/gpt-oss-20b`

## Decision log

- 2026-11-16: Python backend (user choice).
- 2026-11-16: Groq free tier, model off the critical path, `GAVEL_LLM=off` mode (user requirement).
- 2026-11-16: No hosted deployment; clean-clone setup is mandatory (user decision).
- 2026-11-16: Cleanup PR against a separate public demo-app repo, created after the window opens; local-git first (user decision).
- 2026-11-16: Interval chart and chance to win over time replace Beta curves (user approved).

## Change control

After lock, any change to this file needs a new decision record above and the user's approval. No "let me just try X" during the build.
