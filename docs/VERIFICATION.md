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

## Flagsmith Cloud

The same GAVEL code, unchanged, also ran against Flagsmith Cloud (api.flagsmith.com, free plan), with Flagsmith's MCP server container pointed at Cloud. `scripts/seed_cloud.py` set up the project; gavel-api ran with the settings it writes to `.env.cloud` (not committed). Evidence is in `evidence/cloud/`.

| What happened on Cloud | Evidence |
|---|---|
| Creating an experiment set the flag's default weights to 0, as on self-hosted (finding 1) | seed output: "default weights after start [0.0, 0.0]" |
| `signup_form`, weights left at 0: every arm above the floors, `srm_p_value` null, GAVEL refused (exit 20) and the setup check showed the fix | `evidence/cloud/signup_form-before.json` |
| The fix, run with the Flagsmith CLI against Cloud, set `three_fields` to 50%. The next results had `srm_p_value` 0.66 and GAVEL proposed the ship | `evidence/cloud/signup_form-after.json` |
| `checkout_cta` crossed 95% (bold 96.4%, `srm_p_value` 0.082). Approved with `gavel.cli approve`; `complete/` returned 200 and the read-back confirmed it at +2.528 s; the cleanup PR opened at +11.690 s | `evidence/cloud/run-checkout_cta-p1.md`, [gavel-demo-storefront#9](https://github.com/RAK2315/gavel-demo-storefront/pull/9) |
| Afterwards, Flagsmith Cloud served `bold` to 40 of 40 new identities through the edge API | read with the Flagsmith Python SDK after the run (not saved to a file) |

One difference from self-hosted: Cloud environments use v2 feature versioning, so environment defaults cannot be edited with a `PUT` to the feature state ("Use the environment feature version endpoint instead"). The seed publishes a version instead. GAVEL's own calls were unaffected: its one write is `complete/`, and the fix and undo commands it shows go through the Flagsmith CLI, which handled v2 versioning in this run.
