# 05 Data model

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

`gavel/schema.sql` is the runnable schema (moved from plan/ when the build started). This doc and that file must stay in sync.

GAVEL stores only three kinds of thing: what Flagsmith said (observations), what GAVEL proposed (proposals), and what happened (the decision log). It never stores a statistic it computed.

```mermaid
erDiagram
  observation ||--o{ proposal : "evidence for"
  proposal ||--o{ decision_log : "events"
  refresh_ledger
  explanation_cache
  observation {
    int id PK
    text env_key
    int experiment_id
    text observed_at
    text results_json
    text exposures_json
    text results_as_of
    int is_final
  }
  proposal {
    int id PK
    int experiment_id
    int observation_id FK
    text verdict
    text recommendation
    text winner_key
    text decision_json
    text planned_calls_json
    text policy_hash
    text status
    text created_at
  }
  decision_log {
    int seq PK
    text at
    text actor
    text kind
    int proposal_id FK
    text payload_json
  }
```

## Tables

- **observation**: one row per successful read after a refresh. `results_json` and `exposures_json` are the MCP tool responses byte for byte. `results_as_of` and `is_final` are copied out for indexing. Append-only.
- **proposal**: one row per raised recommendation that needs a human. `decision_json` is the engine output (verdict, recommendation, fired_rule, evidence, refusal_reason). `planned_calls_json` is the exact list shown on the card. `status` is the only column that changes, enforced by trigger.
- **decision_log**: append-only. Update and delete are rejected by triggers. Carries `env_key` and `experiment_id`, so a reset's history stays separate.
- **refresh_ledger**: one row per experiment and kind, holding `next_allowed_at`, `last_refresh_at` (when Flagsmith last accepted a refresh, which tells the watcher a fresh read is due) and `last_status`. Mutable.
- **explanation_cache**: `key` (sha256 of the decision plus policy hash), `text`, `source`. Mutable cache.

## Enums

- **verdict**: `winning`, `losing`, `inconclusive`, `insufficient_data`, `invalid`. Recomputed from each observation; there is no transition graph.
- **recommendation**: `ship`, `rollback`, `stop_inconclusive` (all actionable, raise a proposal), `wait` (refusal for insufficient data, or inconclusive within duration), `investigate` (refusal for invalid). Refusals are shown on the row and logged as `refusal` entries when they first appear, but never become approvable proposals.
- **proposal.status**: initial `open`. `open` goes to `approved`, `rejected` (terminal) or `superseded` (terminal). `approved` goes to `executing`, which goes to `executed` (terminal) or `failed`. `failed` goes to `executing` only through reconcile or a manual retry. The executor and reconcile are the only writers.
- **decision_log.kind**: `proposal_raised`, `refusal`, `superseded`, `approved`, `rejected`, `intent`, `applied`, `verified`, `reconciled`, `error`, `policy_applied`.
- **decision_log.actor**: the approver's typed name for `approved` and `rejected`; `gavel` for everything else.

## Permissions

There are no roles. Anyone with the console can approve, and the typed name is recorded. This is deliberate for the demo scope; README notes it.

## Seed data (from scripts/reset-demo.sh)

| Flag | Variants | Scenario | Target state at "hero take ready" |
|---|---|---|---|
| `checkout_cta` | control, `bold`, `subtle` | healthy; bold converts at about 1.5x control | `bold` chance to win 0.91 to 0.94 (`inconclusive`); fast-forward +400 crosses 0.95 |
| `pricing_banner` | control, `annual_first` | 35% of control exposures dropped (simulated logging bug); treatment clearly better | chance to win above 0.95, `srm_p_value` below 0.001, `invalid`, `investigate` |
| `onboarding_tooltip` | control, `video` | 44 identities | arms around 22, `insufficient_data`, `wait` |
| `search_ranking` | control, `semantic` | no real effect | `inconclusive`; when the policy's max duration is edited down, `stop_inconclusive` |

Identity keys: `gavel-<flag>-<00000 to 99999>`, contiguous and never reused, so there is no accidental quarantine. Rates are tuned on day 1 against the real engine; the targets above are the acceptance criteria, not the inputs.
