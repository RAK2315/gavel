# 09 Risks

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

| # | Risk | Likelihood | Impact | Early signal | Fallback (keep the hero first) |
|---|---|---|---|---|---|
| 1 | The refresh limit eats recording time | high | medium | fumbled takes | Reset between takes (new experiments get a fresh limit); the console countdown shows when a take is ready; record by segment |
| 2 | The seed does not hit the target states (near 93%, SRM above 95%) on the real engine | medium | high | Phase 0 tuning drags past 11:30 | Tune identity counts, not rates; keep the spike recipe from experiment z, which already gave 0.985 and SRM 0.00005 |
| 3 | A Flagsmith `latest` image changes behaviour mid-window | low | high | reset results differ from the spike | Digests pinned 18 Nov (02-stack.md); compose uses digests only, and nothing is pulled by tag during the window |
| 4 | Memory pressure while recording | medium | high | free RAM below 1.5 GB in the dry run | `.wslconfig` cap (in effect since 18 Nov: WSL sees 3.9 GB plus 2 GB swap) and closing everything; then the prepared VM (45 min) |
| 5 | WSL distro stops and the containers die | high | medium | containers exit when idle | A keep-alive session in `scripts/setup.sh` instructions; `restart: unless-stopped` in compose |
| 6 | Groq limits or JSON Schema compile flaky | medium | low | 429s or invalid JSON | A hand-written compiled policy is committed; template explanations; `GAVEL_LLM=off` |
| 7 | GitHub PR step fails on camera | low | high | `gh` auth expired | Check `gh auth status` before recording; the PR writer falls back to the local branch and labels it "not pushed" |
| 8 | Crash between rollout and complete | low | high | an intent without applied in the log | Reconcile on startup; tested in Phase 2 |
| 9 | Pre-build ruling goes against us | unknown | high | the organisers' answer | Nothing is committed or published before the window; spike and plan stay uncommitted |
| 10 | The ship sequence's 0.3 s gap pollutes the final results | low | low | final payload differs from the last snapshot | Exposures in a 0.3 s window are negligible; README notes the ordering and why |
| 11 | Flagsmith changes the null-inference behaviour mid-beta | low | medium | inference present below floors | The engine decides from the floors first; a fixture covers this case |
| 12 | The Windows binary block also affects other tools | low | low | Permission denied | Run tools in WSL or in containers |
