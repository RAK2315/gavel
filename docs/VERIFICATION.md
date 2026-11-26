# Verification: every Flagsmith call GAVEL makes, and where its real response is recorded

Everything below was run against self-hosted Flagsmith 2.295.2 (compose pinned by digest). Traffic was simulated with the Flagsmith Python SDK; every Flagsmith call was real. Environment keys in the logs belong to throwaway demo environments.

## Calls GAVEL makes while running

| Call | Surface | What GAVEL uses it for | Code | Real response recorded in |
|---|---|---|---|---|
| `list_experiments` | Flagsmith MCP server | Every tick: which experiments to watch | `gavel/flagsmith/reads.py` | `evidence/replay/before.json` (`/experiments`, the experiments GAVEL listed) |
| `get_experiment` | Flagsmith MCP server | The rollout split, status, metrics; and read back after `complete/` to confirm it took effect | `gavel/flagsmith/reads.py`, `gavel/executor.py` | `evidence/run-checkout_cta-p6.json`, row `verified` (`source: flagsmith:get_experiment`) |
| `get_experiment_results` | Flagsmith MCP server | Chance to win, lift and interval, arm counts, `srm_p_value`, `is_final` | `gavel/flagsmith/reads.py` | `evidence/replay/*.json` (`/experiments/{id}/observations`); `spike/repro/logs/f1_srm_null_while_running.txt` |
| `get_experiment_exposures` | Flagsmith MCP server | Quarantined identities (`excluded_identities`) | `gavel/flagsmith/reads.py` | `evidence/replay/*.json` |
| `POST .../results/refresh/`, `POST .../exposures/refresh/` | Admin API | Ask Flagsmith to compute, at most once per 5 minutes; 429 is respected, 400 "final" stops it | `gavel/flagsmith/writes.py` | `spike/repro/logs/f1_srm_null_while_running.txt` (202), `f4_complete_does_not_compute.txt` (429, then 400 final) |
| `POST .../complete/` with `rollout_decision` | Admin API | The one write an approval can make: ends the experiment and serves the decision to everyone | `gavel/flagsmith/writes.py`, `gavel/executor.py` | `evidence/run-checkout_cta-p6.json` (`applied`, status 200); `spike/repro/logs/f2_complete_requires_rollout_decision.txt` (400 without a body) |
| `GET /api/v1/environments/{env}/featurestates/?feature=` | Admin API | The flag's default variant weights, for the setup check | `gavel/flagsmith/admin.py` | `spike/repro/logs/f1_srm_null_while_running.txt`; `evidence/setup-fix-signup_form.md` |
| `GET /api/v1/flags/` (environment "gavel control") | Flags API, environment key | Reads `gavel_actions_enabled` before every step; fails closed | `gavel/flagsmith/switch.py` | `evidence/replay/before.json` (`/health`, `actions`) |

## Calls made by the setup script and the simulator, not by GAVEL's decisions

| Call | Surface | Code |
|---|---|---|
| `flagsmith feature create`, `flagsmith feature variant add`, `flagsmith flag update --weight` | Flagsmith CLI 2.0.0, in its container | `scripts/seed.py` |
| Create environment, metric, experiment, start | Admin API | `scripts/seed.py` |
| `get_identity_flags`, `track_exposure_event`, `track_event` | Flagsmith Python SDK 6.5.1 | `sim/simulator.py` |

## Runs you can check on GitHub

| What | Link |
|---|---|
| Approved from GitHub: issue with the exact calls, `/approve` comment, GAVEL's report, issue closed | [gavel-demo-storefront#4](https://github.com/RAK2315/gavel-demo-storefront/issues/4) |
| The cleanup PR that run opened | [gavel-demo-storefront#5](https://github.com/RAK2315/gavel-demo-storefront/pull/5) |
| The cleanup PR from the console-approved run | [gavel-demo-storefront#2](https://github.com/RAK2315/gavel-demo-storefront/pull/2) |
| Upstream issues for the platform findings | [Flagsmith/flagsmith#9128](https://github.com/Flagsmith/flagsmith/issues/9128), [#9129](https://github.com/Flagsmith/flagsmith/issues/9129) |

## Timelines

- `evidence/run-checkout_cta-p4.md`: approved in the console. Winner confirmed in Flagsmith at +0.621 s, PR open at +7.914 s.
- `evidence/run-checkout_cta-p6.md`: approved by a GitHub comment. Winner confirmed at +2.086 s, PR open at +11.095 s.
- `evidence/setup-fix-signup_form.md`: the setup check's suggested command, run once, brought Flagsmith's SRM check back.

Each is one run, exported from the decision log by `scripts/export_run.py`.
