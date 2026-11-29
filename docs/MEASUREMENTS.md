# Measurements

Every number the README, the console copy or the demo script states, and where it was measured. If a number is not here, it is quoted from a linked source or it should not be in the repo. Flagsmith's own statistics are never listed here: the console shows them live, labelled with the call they came from.

## Platform behaviour (Flagsmith 2.295.2)

| Claim | Measured value | Where |
|---|---|---|
| Image is v2.295.2 | container `CI_COMMIT_SHA` 5369ece3... equals the tag's commit | docs/SPIKE.md, Environment |
| `srm_p_value` with zeroed defaults | `null` (blue read 0.9706 chance to win) | spike/repro/logs/f1_srm_null_while_running.txt |
| `srm_p_value` with weights restored | 0.107; earlier run 0.370 and 0.326 | f1 log; spike/verify_v2295_log.txt |
| `complete/` without a body | HTTP 400 `{"rollout_decision":["This field is required."]}` | spike/repro/logs/f2_complete_requires_rollout_decision.txt |
| Served after a `variant` decision | 200 of 200 new identities got the variant | f2 log |
| Final `srm_p_value` after completion | `null` in four runs (0.933, 0.812, 0.914 while running; 0.971 in the live demo) | f3 and f4 logs; spike/verify_v2295_log.txt; evidence/run-checkout_cta-p4.md |
| Results after completion, no refresh | unchanged `as_of`, `is_final: false` at 5 s and 60 s | spike/repro/logs/f4_complete_does_not_compute.txt |
| Non-cohort identities, 50% rollout | 201 / 59 / 40 of 300 with zeroed defaults; 110 / 100 / 90 after restore | spike/repro/logs/f5_weight_restore_outside_cohort.txt |
| Setup check's fix on `signup_form`, Flagsmith Cloud | `srm_p_value` null before; 0.658 after | evidence/cloud/signup_form-before.json, signup_form-after.json |
| Setup check's fix on `signup_form` | `srm_p_value` null before; 0.8003 on the next results after the command | evidence/setup-fix-signup_form.md |
| A reset where Flagsmith's own bucketing failed SRM | search_ranking 341 / 259 of 600, `srm_p_value` 0.00082 | docs/SPIKE.md (observed during a smoke-test reset) |

## GAVEL's own timings

| Claim | Measured value | Where |
|---|---|---|
| Approve to completion confirmed by reading Flagsmith back | 0.621 s (one run) | evidence/run-checkout_cta-p4.md |
| Approve to cleanup branch pushed and PR opened on GitHub | 7.914 s (one run, gavel-demo-storefront#2) | evidence/run-checkout_cta-p4.md |
| GitHub `/approve` comment picked up to completion confirmed | 2.086 s (one run) | evidence/run-checkout_cta-p6.md |
| Flagsmith Cloud: approve to completion confirmed | 2.528 s (one run) | evidence/cloud/run-checkout_cta-p1.md |
| Flagsmith Cloud: approve to PR opened | 11.690 s (one run, gavel-demo-storefront#9) | evidence/cloud/run-checkout_cta-p1.md |
| Flagsmith Cloud: new identities served the winner after completion | 40 of 40 got `bold` | docs/VERIFICATION.md, Flagsmith Cloud |
| GitHub `/approve` comment picked up to PR opened | 11.095 s (one run, gavel-demo-storefront#5) | evidence/run-checkout_cta-p6.md |
| Demo reset (`scripts/reset-demo.sh`) | 65 s on one timed run (`time bash scripts/reset-demo.sh`), 97 s on a later one (the seed's own printout); it varies by run | this file; seed output |
| Manual routine, by hand in Flagsmith's UI | not yet measured: the owner times one run (n = 1) | docs/DEMO.md, "The manual routine" |

## Resources

| Claim | Measured value | Where |
|---|---|---|
| Memory of the stack | 620 MiB API, 363 MiB task processor, 307 MiB Postgres, 118 MiB MCP: 1408 MiB total, measured with `docker stats --no-stream` while five reproduction scripts and a smoke test were running | this file |

## Demo seed inputs (simulated traffic, not results)

These are inputs to the simulator in `sim/scenarios.py`, not measurements of anything. What Flagsmith then reports per arm varies by reset, because Flagsmith buckets identities by hash; the console shows the real counts.

| Scenario | Identities sent at seed | Note |
|---|---|---|
| checkout_cta | 900 | +400 per fast-forward |
| pricing_banner | 700 | 35% of control exposures are dropped on purpose (a simulated logging bug) |
| onboarding_tooltip | 44 | below Flagsmith's documented floor of 50 per variation; one reset gave 25 control / 19 video |
| search_ranking | 600 | same conversion rate in both arms |
| exit_popup | 700 | the variant converts at half control's rate |
| signup_form | 700 | default weights left at 0 on purpose, so Flagsmith's SRM check returns no value |

## Tests

| Claim | Value | Where |
|---|---|---|
| Unit tests | 74 passed (`uv run pytest -m "not e2e"`) | test_engine, test_flagsmith_client, test_executor |
| End to end | 1 passed (`uv run pytest -m e2e`): reset, six experiments, the setup check's fix, a real approved rollback read back from Flagsmith | tests/test_smoke.py |
