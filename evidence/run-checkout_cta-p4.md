# One real run: proposal 4, checkout_cta

Exported from the decision log by `scripts/export_run.py 4`. Raw rows: `run-checkout_cta-p4.json`. Traffic was simulated (Flagsmith Python SDK); every Flagsmith call was real.

| Recorded at (UTC) | After approval | Kind | Actor | Step or detail |
|---|---|---|---|---|
| 2026-11-26T14:53:07.243228Z |  | proposal_raised | gavel | ship |
| 2026-11-26T14:53:16.423920Z | +0.000 s | approved | Demo approver |  |
| 2026-11-26T14:53:16.479758Z | +0.056 s | intent | gavel | POST 84/complete/ {"rollout_decision": "variant", "rollout_variant": 115} |
| 2026-11-26T14:53:16.802514Z | +0.379 s | applied | gavel | complete |
| 2026-11-26T14:53:17.044686Z | +0.621 s | verified | gavel | complete ok=True (flagsmith:get_experiment) |
| 2026-11-26T14:53:17.102873Z | +0.679 s | intent | gavel | GIT demo-app {"flag": "checkout_cta", "keep": "bold", "delete": ["control", "subtle"]} |
| 2026-11-26T14:53:24.338327Z | +7.914 s | applied | gavel | pr |
