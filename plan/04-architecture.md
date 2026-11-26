# 04 Architecture

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

## Components

| Component | Single responsibility |
|---|---|
| `gavel/flagsmith/` | All Flagsmith I/O. `reads.py` (MCP), `writes.py` (Admin API), `refresh.py` (the 300 s ledger and Retry-After). Nothing else talks to Flagsmith. |
| `gavel/watcher.py` | The loop: decide what to refresh, read, store the observation, call the engine, raise or supersede proposals. |
| `gavel/policy/engine.py` | Pure decision function. No I/O, no clock reads (`now` is passed in), no arithmetic on statistics. |
| `gavel/policy/compiler.py` | Setup-time only: policy.md to policy.compiled.json, through Groq JSON Schema mode, validated with pydantic. |
| `gavel/executor.py` | Runs approved proposals: intent, call, applied, verify. `reconcile()` on startup. |
| `gavel/narrator.py` | Explanation text: cache, then Groq, then template. Never raises. |
| `gavel/pr_writer.py` | Git branch and diff on the demo-app clone; push and `gh pr create` only when configured. |
| `gavel/store.py` | The only module that touches SQLite. |
| `gavel/api.py` | FastAPI routes for the UI. Thin: calls store, executor and simulator. |
| `sim/simulator.py` | Traffic generator using the Flagsmith SDK. Separate module, labelled, with its own routes under `/sim`. |
| `ui/` | React console. Reads only GAVEL's API, never Flagsmith directly. |
| `scripts/` | `setup.sh`, `reset-demo.sh`, `bootstrap.py`, `seed.py` (uses the CLI container plus the Admin API). |

## Diagram

```mermaid
flowchart LR
  subgraph Browser
    UI[GAVEL console]
  end
  subgraph GAVEL[gavel-api: FastAPI + watch loop]
    API[api.py] --> ST[(SQLite gavel.db)]
    W[watcher.py] --> ENG[policy/engine.py]
    W --> ST
    EX[executor.py] --> ST
    EX --> PR[pr_writer.py]
    NAR[narrator.py] -.cached.-> ST
    SIM[sim/simulator.py]
  end
  subgraph Flagsmith[Flagsmith self-hosted]
    MCP[flagsmith-mcp] --> FSAPI[Flagsmith API]
    FSAPI --> PG[(Postgres + events)]
    TP[task processor] --> PG
  end
  UI -- poll 2s --> API
  W -- reads --> MCP
  W -- refresh --> FSAPI
  EX -- rollout, complete --> FSAPI
  SIM -- SDK events --> FSAPI
  PR -- git push, gh pr create --> GH[GitHub demo-app repo]
  NAR -.optional.-> GROQ[Groq API]
  SEED[scripts/seed.py + flagsmith CLI container] --> FSAPI
```

## Data flow: the hero moment

```mermaid
sequenceDiagram
  participant P as Presenter
  participant UI
  participant API as gavel-api
  participant SIM as simulator
  participant W as watcher
  participant FS as Flagsmith API
  participant M as Flagsmith MCP
  participant DB as SQLite
  participant GH as GitHub
  P->>UI: Fast-forward +400
  UI->>API: POST /sim/checkout_cta/fast-forward {n:400}
  API->>SIM: send 400 identities (SDK, flush)
  Note over W: tick: ledger says refresh allowed
  W->>FS: POST results/refresh, exposures/refresh (202)
  W->>M: get_experiment_results, get_experiment_exposures
  M-->>W: payload (lift, ci, chance_to_win, srm, excluded)
  W->>DB: insert observation (verbatim JSON)
  W->>W: engine.evaluate -> winning, ship bold
  W->>DB: insert proposal + log proposal_raised
  UI->>API: GET /experiments (poll)
  API-->>UI: verdict winning, open proposal
  P->>UI: Approve, typing approver name
  UI->>API: POST /proposals/{id}/approve {approver}
  API->>DB: log approved
  API->>DB: log intent rollout
  API->>FS: PATCH rollout (bold 100)
  API->>DB: log applied rollout
  API->>DB: log intent complete
  API->>FS: POST complete
  API->>DB: log applied complete, schedule final refresh
  API->>DB: log intent pr
  API->>GH: push branch, gh pr create
  API->>DB: log applied pr (url)
  UI->>API: poll -> completed, final pending until HH:MM, PR url
```

## Interface contracts (gavel-api, base `http://localhost:8010/api`)

All responses are JSON. Errors are `{ "error": { "code": str, "message": str } }`.

- `GET /health`: `{ "flagsmith": "ok" | "unreachable", "mcp": "ok" | "unreachable", "llm": "on" | "off" | "degraded", "watcher": { "last_tick_at": iso, "running": bool } }`. The UI shows a full-width error state when Flagsmith or MCP is unreachable. No stale numbers render as current.
- `GET /experiments`: list of
  ```
  { id, name, flag, status, started_at, ended_at,
    variants: [{ key, is_control, rollout_pct }],
    latest: { observed_at, as_of, is_final, source: "flagsmith:get_experiment_results",
              arms: [{ key, n, conversions }], excluded_identities,
              srm_p_value | null,
              inference: [{ key, lift, ci_low, ci_high, chance_to_win } | { key, null: true }] } | null,
    decision: { verdict, recommendation, fired_rule, refusal_reason | null, evidence: [...] } | null,
    open_proposal_id | null,
    next_refresh_at: iso | null,
    final_pending_until: iso | null }
  ```
- `GET /experiments/{id}/observations`: `[{ observed_at, as_of, chance_to_win: {key: float|null}, lift: {...}, ci_low: {...}, ci_high: {...}, excluded_identities }]`. Values are copied out of the stored verbatim JSON, never computed.
- `GET /proposals/{id}`: `{ id, experiment_id, verdict, recommendation, winner_key | null, fired_rule: { text, compiled }, evidence, explanation: { text, source: "model" | "template" }, planned_calls: [{ step, method, path, body }], status }`
- `POST /proposals/{id}/approve` `{ approver: str (1-40 chars) }` returns 202 `{ execution: "started" }`. 409 if not `open`. 400 if no approver.
- `POST /proposals/{id}/reject` `{ approver, reason? }` returns 200.
- `GET /log?after_seq=n`: append-only rows `{ seq, at, actor, kind, proposal_id, payload }`.
- `GET /policy`: `{ text, compiled, compiled_hash, compiled_at }`. `POST /policy/compile` `{ text }` returns `{ compiled, diff }` (V2). `POST /policy/apply` `{ compiled_hash }`.
- `POST /sim/{flag}/fast-forward` `{ n: int <= 1000 }` returns `{ sent: {key: count}, took_ms }`. `GET /sim/status` returns `{ scenarios: [...], label: "Simulated traffic" }`.

## Flagsmith calls (exact)

Reads (MCP tools, argument `environment_api_key`): `list_experiments`, `get_experiment(experiment_id)`, `get_experiment_results(experiment_id)`, `get_experiment_exposures(experiment_id)`.

Writes (Admin API, `Authorization: Api-Key $FLAGSMITH_ORG_API_KEY`):
- `POST /api/v1/environments/{env}/experiments/{id}/results/refresh/`: 202. 429 means read `Retry-After`. 400 "Results are final" means terminal final state.
- `POST .../exposures/refresh/`: same.
- `PATCH /api/v1/environments/{env}/experiments/{id}/rollout/` `{ enabled: true, rollout_percentage: 100, feature_state_value: {type: "string", value: "control"}, multivariate_feature_state_values: [{multivariate_feature_option: <winner>, percentage_allocation: 100}, {<others>: 0}] }`. To roll back to control, all variants are 0.
- `POST .../experiments/{id}/complete/`: 200. A 400 counts as applied only if a following `GET` shows `status: completed`.

## Watch loop rules

- Tick every 5 s. For each experiment from `list_experiments`:
  - `running`, refresh allowed (ledger `next_allowed_at <= now`): refresh both, sleep 1.5 s, read both, store observation, evaluate.
  - `running`, not allowed: re-evaluate the latest stored observation only if the policy hash changed (the policy edit beat).
  - `completed` and the latest observation not `is_final`: refresh at `next_allowed_at`, then stop.
- Ledger: on 202, `next_allowed_at = now + 300 s`. On 429, `next_allowed_at = now + Retry-After`. It is stored in SQLite so restarts respect it.
- A new open proposal supersedes the previous open one for the same experiment when the recommendation changes. Only one open proposal per experiment.

## Executor rules

- Steps for `ship`: `rollout`, `complete`, `schedule_final_refresh`, `pr`. For `rollback` and `stop_inconclusive`: `rollout` (control), `complete`, `schedule_final_refresh`, `pr` (deletes the treatment branches).
- Each step: log `intent` (step, request), make the call, log `applied` (status, response excerpt), then `verify` (a GET that confirms the effect).
- Idempotence: `rollout` is a PUT-like full state and safe to repeat. A `complete` returning 400 with GET status `completed` counts as applied. `pr` checks for an existing branch or PR before creating one.
- `reconcile()` at startup: for each proposal `executing` with an intent but no matching `applied`, GET the experiment, decide which steps are actually done (rollout matches the winner at 100; status completed), log `reconciled`, and continue from the first step not done.

## File layout and seams

```
gavel/                  Python package (backend)
  api.py  watcher.py  executor.py  narrator.py  pr_writer.py  store.py  config.py
  flagsmith/ reads.py writes.py refresh.py types.py
  policy/ engine.py compiler.py schema.py templates.py
sim/simulator.py  sim/scenarios.py
policy/policy.md  policy/policy.compiled.json
scripts/setup.sh  scripts/reset-demo.sh  scripts/bootstrap.py  scripts/seed.py
tests/test_engine.py  tests/test_flagsmith_client.py  tests/test_smoke.py  tests/fixtures/*.json
ui/src/  (App, components/, charts/, api.ts, styles/tokens.css)
docker-compose.yml  Makefile  .env.example  LICENSE  README.md  docs/
```

Seams and why:
- Only `gavel/flagsmith/` calls Flagsmith. This keeps the "every number is Flagsmith's" claim auditable in one folder.
- Only `gavel/store.py` touches SQLite, so the append-only rule is enforced in one place, and by triggers.
- `policy/engine.py` imports nothing from I/O modules, so it is testable with fixtures and provably deterministic.
- No model client outside `narrator.py` and `compiler.py`. A grep for `groq` proves the decision path is model-free.
- The UI talks only to gavel-api, so Flagsmith errors become one error state rather than half-rendered panels.

## External dependencies

| Dep | Auth | Limits | Fallback for demo day |
|---|---|---|---|
| Flagsmith API (local) | Organisation API key | refresh once per 300 s per experiment | Error state; reset between takes |
| Flagsmith MCP (local) | same key, forwarded | none observed | If MCP is down, the error state names MCP. No silent switch to the API, so the demo stays honest. |
| Groq | `GROQ_API_KEY` | see ADR-001 | Template explanations; `GAVEL_LLM=off` |
| GitHub | `gh` auth on the host | normal | Local PR preview (branch and diff), labelled "not pushed" |

## Environment variables

- Flagsmith: `FLAGSMITH_API_URL` (http://localhost:8000), `FLAGSMITH_MCP_URL` (http://localhost:8002/mcp), `FLAGSMITH_ORG_API_KEY`, `FLAGSMITH_ENV_KEY` (written by reset), `FLAGSMITH_PROJECT_ID`.
- Bootstrap: `FLAGSMITH_ADMIN_EMAIL`, `FLAGSMITH_ADMIN_PASSWORD` (only for project and environment creation, because the org key gets 403 on project create).
- Model: `GAVEL_LLM` (`on` | `off`), `GROQ_API_KEY`, `GROQ_MODEL` (`openai/gpt-oss-20b`).
- PR: `DEMO_APP_PATH` (local clone), `DEMO_APP_REMOTE` (empty until the window opens), `GH_TOKEN` (optional; otherwise the `gh` login).
- App: `GAVEL_DB_PATH` (data/gavel.db), `GAVEL_TICK_SECONDS` (5).
