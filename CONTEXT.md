# GAVEL: context

The agent that closes experiments. Toggle Wars (WeMakeDevs x Flagsmith), Track 02 "AI Agents and Feature Flags". Solo build, 26 Nov 2026 08:00 IST to 29 Nov 2026 20:00 IST.

One line: Flagsmith tells you which version is winning. GAVEL is what actually calls it, and asks you first.

## Protected (copied from brief.md; em dashes replaced, wording otherwise verbatim)

- **usp:** GAVEL won't let you ship a winner Flagsmith's own data can't back. On Flagsmith 2.295 the completion dialog pre-selects the leading variant, and the SRM check returns null for an experiment set up the usual way, so nothing verifies the split that winner came from. GAVEL is that check: it refuses a 97% reading on a broken split, no model decides anything, and a named human approves the exact call before any write.
- **hero_moment:** an experiment's chance-to-beat-control crosses 95% live on screen. The agent raises an approval card showing the verdict, the lift with its credible interval, the exposure counts, and the exact API calls it intends to make. One click. Traffic visibly flips to 100% on the winning variant, the experiment closes, and a GitHub PR appears deleting the losing code branch.
- **showpiece:** a policy engine that evaluates natural-language stopping rules against live Bayesian posterior state, with guardrails and an auditable decision record, and that is correct about *not* acting. Refusing to call an experiment that has not cleared Flagsmith's data-sufficiency floors (every arm needs at least 50 identities; conversion metrics also need at least 5 conversions) is harder and more impressive than calling one that has.

Note on "Bayesian posterior state": Flagsmith presents its engine as Bayesian. The payload is lift, a 95% credible interval and chance to win, computed as a normal approximation (see docs/SPIKE.md). GAVEL reads those numbers and never computes its own.

## Vocabulary

- **Experiment**: a Flagsmith experiment on one multivariate flag. Status `created`, `running`, `paused` or `completed`. One flag can be in only one active experiment.
- **Variant**: a multivariate option, identified by its `key`. `control` is the flag's default value.
- **Arm**: one variant's share of the experiment, including control.
- **Refresh**: `POST .../results/refresh/` or `.../exposures/refresh/`. The only thing that makes Flagsmith compute results. One per experiment per 5 minutes.
- **Observation**: one refresh response, stored verbatim with the time GAVEL read it. GAVEL's memory of what Flagsmith said, never a number GAVEL computed.
- **Floors**: Flagsmith's documented data-sufficiency minimums: 50 identities per arm, 5 conversions per arm for conversion metrics.
- **SRM**: sample ratio mismatch. Flagsmith's `srm_p_value`; below 0.001 means the traffic split is broken.
- **Quarantined identity**: an identity seen in more than one variant. Excluded from all counts and reported as `excluded_identities`.
- **Guardrail metric**: a metric that must not get worse (`expected_direction` `not_decrease` or `not_increase`).
- **Policy**: the plain-English stopping rules in `policy/policy.md`.
- **Compiled policy**: `policy/policy.compiled.json`, the deterministic rule set produced from the policy once at setup time and reviewed by a human. The watch loop reads only this.
- **Verdict**: exactly one of `winning`, `losing`, `inconclusive`, `insufficient_data`, `invalid`. Never collapsed.
- **Recommendation**: exactly one per experiment: `ship`, `rollback`, `stop_inconclusive`, `wait`, `investigate`. `wait` and `investigate` are refusals.
- **Proposal**: a recommendation that needs a human: the verdict, the evidence, and the exact planned API calls.
- **Approval**: a named human accepting a proposal. Logged with who, what, when.
- **Decision log**: append-only record of every proposal, approval, intent, applied call and reconciliation.
- **Intent**: a decision-log entry written before an executor call is made, so a crash can be reconciled.
- **Ship sequence**: one `complete/` call with the rollout decision (winner, or control), which serves it to every identity on Flagsmith 2.295; then the cleanup change; then the watch loop's finalizing refresh, a follow-up that needs no approval.
- **Demo app**: the small storefront repo whose code holds the flag branches. GAVEL opens cleanup PRs against it.
- **Simulator**: the labelled traffic generator that sends exposure and conversion events with stable identity keys.

## Scope cut line

In: watch loop, policy engine and compiled policy, five verdicts, refusals (insufficient data, SRM, quarantine growth), approval gate, executor with write-ahead intents and reconcile, decision log, console UI with interval and chance-to-win charts, labelled simulator with fast-forward, cleanup PR against the demo app, reset script, clean-clone setup.

Out: hosted deployment, auth, setup-side features (creating experiments from prompts), mid-experiment reweighting, release pipelines and change requests, any local statistics.

Cut order if time runs short: cleanup PR writer, then policy-editing UI (ship a static policy file), then simulator polish. Never cut the refusal behaviour.
