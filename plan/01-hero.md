# 01 Hero

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

## Hero moment spec

**On screen, before (0:10):** the experiment row `checkout_cta` (control vs `bold` vs `subtle`) shows verdict `inconclusive`, chance to beat control for `bold` at 91 to 93%, and a "next refresh in 0:42" countdown. The chance-to-win chart shows 2 to 3 prior observations climbing toward a dashed 95% policy line. The sim panel, labelled "Simulated traffic", has a "+400" button per experiment.

**Trigger:** the presenter clicks fast-forward. The simulator sends 400 identities (stable keys continuing the sequence) in about 5 seconds and flushes. When the refresh countdown hits zero (the take is timed so this happens within 10 seconds), GAVEL calls `results/refresh/`, reads through MCP, and stores the observation.

**The moment (within 2 s of the refresh):** the chart gains a new point above the dashed line. The verdict chip changes to `winning`. The approval card slides up and shows:
- Verdict and recommendation: `winning`, `ship bold`.
- Lift +X% with its 95% interval [lo, hi], drawn as an interval bar against zero. Labelled `flagsmith:get_experiment_results`, with the observation's `as_of`.
- Exposure bar per arm: counts, plus the quarantined slice (`excluded_identities`). Labelled `flagsmith:get_experiment_exposures`.
- The rule that fired, quoted from the plain-English policy, with its compiled form.
- The planned calls, in order, as literal method, path and body: `PATCH .../experiments/{id}/rollout/` (bold 100), `POST .../experiments/{id}/complete/`, `POST .../results/refresh/` (scheduled for HH:MM), and the PR on the demo-app repo.
- An approver name field and Approve / Reject.

**After (0:35 to 0:55):** Approve. The traffic-split bar animates from 34/33/33 to 0/100/0 within 1 s of the rollout call. The status becomes `completed`, with "final results pending until HH:MM" showing the last snapshot. The decision log gains intent and applied rows. The PR link appears with its number, and clicking it opens GitHub showing the deletion of the `subtle` and control branches of the component.

**Numbers:** approve to traffic flipped under 1.5 s. Approve to PR link under 10 s. Refresh accepted to verdict on screen under 3 s (Flagsmith computes in 0.13 to 0.45 s, plus a 2 s UI poll).

## Showpiece spec

**What:** `gavel/policy/engine.py`, a pure function `evaluate(snapshot, policy, now) -> Decision`. `snapshot` holds Flagsmith's latest results and exposures for one experiment, plus the experiment's metadata. `policy` is the compiled rule set.

**Why it is hard:** the five verdicts have a strict precedence, and the right answer is often to refuse:
1. `invalid` if `srm_p_value < policy.srm_alpha` (0.001), or if quarantine has grown past `policy.max_quarantine_share`. This is checked first because a broken split poisons every other number, even a 98% chance to win.
2. `insufficient_data` if any arm has `n < 50`, or, for a conversion metric, `sum < 5`. Read from the raw `variants` counts, the documented floors. A null `inference` is corroboration only, so if Flagsmith changes null behaviour the verdict survives.
3. A guardrail metric whose chance of being worse exceeds `policy.guardrail_kill` gives `losing` with `rollback`, even if the primary metric is winning.
4. `winning` if the best treatment's `chance_to_win >= policy.ship_threshold`, `losing` if every treatment's is `<= 1 - ship_threshold`, else `inconclusive`.
5. Then duration: `inconclusive` past `policy.max_duration` gives `stop_inconclusive`.

The engine makes no arithmetic on statistics. It only compares Flagsmith's numbers with thresholds. Every decision carries `fired_rule`, `evidence` (the exact fields read, with their source) and `refusal_reason` where it applies.

**One sentence for judges:** "It watches the numbers Flagsmith produces and knows when they are good enough to act on, and when they are not."

**Proven real in the demo:** the SRM beat shows `chance_to_win` about 0.97 next to `srm_p_value` below 0.001 (the value varies per seed; the console shows Flagsmith's number) and a refusal. The underpowered beat shows 44 identities in total (the per-arm split varies per seed) against the floor of 50 per arm and `insufficient data`. The policy edit beat changes a rule live and the recommendation changes. The model-off mode (`GAVEL_LLM=off`) gives identical decisions, which proves the decision is deterministic code.

## USP amplifiers

| Feature | USP claim it proves |
|---|---|
| Lifecycle strip per experiment: created, running, decided, approved, completed, final, cleaned up | GAVEL owns the half after "running" |
| Source label on every statistic | Flagsmith is the engine; GAVEL is the decision layer |
| "Next refresh in m:ss" countdown, and a note that Flagsmith computes nothing until asked | Platform behaviour (a): the decision layer does not exist without GAVEL |
| Planned calls on the approval card | The human approves exact changes (Track 02 bullet) |
| Cleanup PR | Losers and dead branches actually get removed |
| Manual-versus-GAVEL step comparison at the end | Saves real time, argued by steps, not invented numbers |

## Wow inventory

1. Cold open: dense, live console with four distinct verdicts at once. This step impresses.
2. Hero crossing: the main wow.
3. Flip and PR: a second wow, because the PR is real and clickable.
4. SRM refusal: the credibility wow.
5. Insufficient data: a short transition (15 s) that lands the distinction.
6. Policy edit: shows the plain-English input and the determinism.
7. Decision log: short transition (15 s).
8. Close: short.

## Stack requirements (inputs to 02-stack)

- Read 4 experiments every tick and stay under Flagsmith's refresh limit: 1 refresh per experiment per 300 s, honoured client-side, with 429 `Retry-After` respected.
- Verdict on screen within 3 s of a refresh, so the UI polls every 2 s or receives pushes.
- Approve to rollout under 1.5 s on localhost.
- The simulator sends 400 identities in under 10 s through the official SDK (events need SDK 6.3.0 or later).
- Model calls: 0 on the decision and execute path. At most about 50 an hour for explanations, which is far below Groq's free-tier RPM.
- Whole stack within about 2 GB of RAM in WSL, so recording survives on a 16 GB laptop.
- Charts: 2 small charts per experiment, under 100 points each, so SVG is enough and no canvas or WebGL is needed.
