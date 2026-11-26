# Stopping policy

This is the policy GAVEL applies to every running experiment. Edit it in plain English, then run `make policy`
(or `uv run python -m gavel.policy.compiler`) to compile it, review the diff, and apply it. The watch loop only
reads the compiled file, `policy/policy.compiled.json`. No model reads this file at runtime.

1. Never act on a broken split. If Flagsmith's sample ratio mismatch check gives a p-value below 0.001, the experiment is invalid: investigate, do not ship.
2. Never act on a contaminated experiment. If more than 25 identities have been quarantined for seeing more than one variant, the experiment is invalid.
3. Wait for enough data. Every arm needs at least 50 identities, and for conversion metrics at least 5 conversions, before any decision.
4. Never trust a split that cannot be checked. If every arm has enough data but Flagsmith returns no sample ratio mismatch value, the experiment is invalid.
5. Guardrails come first. If any guardrail metric's chance to win is 10% or lower, meaning it is very likely getting worse, roll back to control, even if the primary metric is winning.
6. Ship a winner. If a variant's chance to beat control on the primary metric is 95% or higher, propose shipping it.
7. Roll back a loser. If every variant's chance to beat control on the primary metric is 5% or lower, propose rolling back to control.
8. Do not run forever. If an experiment is still inconclusive after 14 days, propose stopping it and keeping control.
