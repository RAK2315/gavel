# 03 Features

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

Tags: [MVP] the demo journey breaks without it. [V2] builds if the MVP lands early. [STRETCH] never blocking. (H) marks a feature that serves the hero moment or a USP amplifier, so it is protected from cuts.

## MVP (in build-dependency order)

1. **Clean-clone setup** (H). `make setup` runs the compose stack, bootstrap, seed and policy compile (or uses the committed compiled policy). Accept: a fresh clone reaches a seeded console with 4 experiments, and `make setup` is safe to re-run.
2. **Reset script** (H). `scripts/reset-demo.sh` recreates the demo environment from scratch in under 90 s: new environment, warehouse, 4 flags through the CLI, metrics, experiments, start, default-weight restore through the CLI, initial traffic, first refresh. It prints "hero take ready at HH:MM" (first refresh plus 300 s). Accept: three consecutive runs give the same four verdicts.
3. **Flagsmith client** (H). MCP reads, Admin API writes, refresh with a client-side 300 s ledger, and 429 `Retry-After` honoured. The null states (`results: null`, `payload: null`) are typed, not errors. Accept: tests cover null, 403, 404, 429, 400-final, and 5xx.
4. **Watch loop** (H). Ticks every 5 s. Per running experiment, it refreshes if allowed, reads, stores the observation verbatim, and evaluates. For completed experiments, it schedules the finalizing refresh and stops at `is_final`. Accept: the smoke test reaches a verdict against a seeded instance.
5. **Policy engine** (H). A pure `evaluate()` with the precedence in 01-hero.md, five verdicts and five recommendations. Accept: fixture tests for every verdict and both refusals, plus guardrail and duration cases.
6. **Compiled policy** (H). `policy/policy.md` (plain English) compiles to `policy/policy.compiled.json` (schema-validated), with a human-readable diff shown before it replaces the old one. Accept: the compiled file validates; the loop never calls a model.
7. **Proposals and approval gate** (H). A proposal is raised when a recommendation needs action, with planned calls rendered literally. Approve and reject need an approver name and are appended to the decision log. Accept: the decision log shows who, what and when, and there is no update or delete path.
8. **Executor with intents and reconcile** (H). Write the intent, call, write applied, then verify. A second `complete/` returning 400 with status `completed` counts as applied. On startup, reconcile open intents against Flagsmith. Accept: killing the process between rollout and complete, then restarting, completes the sequence exactly once.
9. **Console UI** (H). Experiment list, detail with charts, approval card, decision log, sim panel, and error state when Flagsmith is unreachable. Accept: the correct-render checks in 06-design-system.md pass.
10. **Simulator** (H). Per-experiment scenarios with stable keys (`gavel-<flag>-<n>`), fast-forward +N, and "Simulated traffic" always visible. Accept: fast-forward of 400 identities finishes in under 10 s; quarantine stays 0 unless the scenario injects it.
11. **Cleanup PR writer** (H, first to cut). Branch, delete the losing component variants in the demo app, commit, render the PR body, then push and `gh pr create` when the remote is configured. Accept: a local run produces a branch with the expected diff; with a remote, a PR URL comes back.

## V2

12. **Explanations** through Groq, cached, with a template fallback. Accept: with `GAVEL_LLM=off` or a 429, a template sentence appears and no error shows.
13. **Policy edit in the UI.** A text area with the policy, a "compile" button, a diff, and "apply". Otherwise edit the file and run `make policy`. Second to cut.
14. **Quarantine-growth signal.** The proposal shows `excluded_identities` over time; growth past the threshold sets `invalid`.
15. **Manual-versus-GAVEL panel** for the closing beat: the step list with the calls GAVEL made.

## STRETCH

16. Slack-style notification preview (local only, no Slack).
17. Pause recommendation for guardrail drops, instead of rollback.
18. Export of the decision log as JSON.
