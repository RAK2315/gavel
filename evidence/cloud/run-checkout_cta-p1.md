# One real run: proposal 1, checkout_cta

Exported from the decision log by `scripts/export_run.py 1`. Raw rows: `run-checkout_cta-p1.json`. Run against Flagsmith Cloud (api.flagsmith.com). Traffic was simulated (Flagsmith Python SDK); every Flagsmith call was real.

| Recorded at (UTC) | After approval | Kind | Actor | Step or detail |
|---|---|---|---|---|
| 2026-11-26T17:27:18.690016Z |  | proposal_raised | gavel | ship |
| 2026-11-26T17:27:37.956182Z | +0.000 s | approved | Demo approver |  |
| 2026-11-26T17:27:38.507024Z | +0.551 s | intent | gavel | POST 700/complete/ {"rollout_decision": "variant", "rollout_variant": 37388} |
| 2026-11-26T17:27:39.556826Z | +1.601 s | applied | gavel | complete |
| 2026-11-26T17:27:40.484020Z | +2.528 s | verified | gavel | complete ok=True (flagsmith:get_experiment) |
| 2026-11-26T17:27:40.728257Z | +2.772 s | intent | gavel | GIT demo-app {"flag": "checkout_cta", "keep": "bold", "delete": ["control", "subtle"]} |
| 2026-11-26T17:27:49.645967Z | +11.690 s | applied | gavel | pr |
