# Progress (live task list)

Status key: [x] done, [?] waiting on the owner

- [x] 1. Platform verified on Flagsmith v2.295.2: all five findings reproduced, scripts in spike/repro/, logs in spike/repro/logs/, write-up in docs/SPIKE.md. Branch taken: finding 1 holds, strong pitch.
- [x] 2. Ship path is one complete/ with rollout_decision; failed runs need a fresh approval; tests/test_executor.py (15 tests); null SRM refused, including on final results.
- [x] 3. README rewritten around the refusal; prior art (GrowthBook, Guardian); no-model paragraph with the sponsor quote; MCP paragraph; unmeasured numbers removed; docs/MEASUREMENTS.md.
- [x] 4. Real PR: public repo gavel-demo-storefront; hero run opened PR #2 (smoke test's rollback PR #1 was closed by the reset, as designed).
- [x] 5. Measured timings on the done state; evidence/run-checkout_cta-p4.md. [?] Manual routine timing by the owner (n = 1).
- [x] 6. Kill switch gavel_actions_enabled: per-step, fail closed, server-side, logged; console pill and locked Approve verified.
- [x] 7. Fifth scenario exit_popup produces losing; centre panel collapses to evidence when the card is open; Playwright checks at 1920x1080 and 1440x900.
- [x] 8. Groq paths removed; ADR-001 records why.
- [x] 9. Two issues drafted in docs/upstream-issues/, filed with the owner's approval.
- [x] 10. Referee MCP tool gavel/referee.py, skill skills/gavel-referee/SKILL.md, one recorded Claude Code run in evidence/referee-run/.
- [x] 11. Video script in docs/DEMO.md, 2:50 to 3:00. [?] Voice-over needs the ElevenLabs key.

Upgrades after the competitor check:
- [x] docs/VERIFICATION.md: every Flagsmith call and where its real response is recorded.
- [x] Undo plan on every planned step: approval card, done state, GitHub issue.
- [x] Setup check: weights at 0 named with the exact fix; sixth scenario signup_form; fix verified once (evidence/setup-fix-signup_form.md).
- [x] Approve from GitHub: issue per proposal, /approve from listed logins, same gate; real run issue #4, PR #5.
- [x] CLI: gavel.cli status, explain, approve, log, with --json and exit codes.
- [x] Judge replay: make judge, recorded frames in evidence/replay/.
- [x] Flagsmith Cloud check: scripts/seed_cloud.py; refusal, setup-check fix and an approved ship verified on Cloud (evidence/cloud/).
- [?] Video, plus a GIF at the top of the README (owner records).
