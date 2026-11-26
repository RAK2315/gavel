# One real run: proposal 6, checkout_cta

Exported from the decision log by `scripts/export_run.py 6`. Raw rows: `run-checkout_cta-p6.json`. Traffic was simulated (Flagsmith Python SDK); every Flagsmith call was real.

| Recorded at (UTC) | After approval | Kind | Actor | Step or detail |
|---|---|---|---|---|
| 2026-11-26T16:10:39.896323Z |  | proposal_raised | gavel | ship |
| 2026-11-26T16:13:30.111627Z | +0.000 s | approved | @RAK2315 (GitHub) |  |
| 2026-11-26T16:13:30.400598Z | +0.289 s | intent | gavel | POST 95/complete/ {"rollout_decision": "variant", "rollout_variant": 128} |
| 2026-11-26T16:13:31.648703Z | +1.537 s | applied | gavel | complete |
| 2026-11-26T16:13:32.197835Z | +2.086 s | verified | gavel | complete ok=True (flagsmith:get_experiment) |
| 2026-11-26T16:13:32.358944Z | +2.247 s | intent | gavel | GIT demo-app {"flag": "checkout_cta", "keep": "bold", "delete": ["control", "subtle"]} |
| 2026-11-26T16:13:41.206934Z | +11.095 s | applied | gavel | pr |
