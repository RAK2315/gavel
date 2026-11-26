> Superseded by docs/research/upgrade-plan.md and the work it led to; kept as the record of the first judging analysis.

# Judging plan: maximise every line of the scorecard

Written 2026-11-23. Sources: the official scorecard (pasted by the owner), the "How a round is played" challenge panel, and `docs/research/competitors-toggle-wars.md` (rules quotes and competitor repos, with citations).

## What is actually scored

All tracks: **Use of Flagsmith, Impact, Creativity, Demo video.** No weights are published. The organisers' blog calls the video "a quarter of the scorecard", so treat the four as equal.

Track 02 adds four things judges look for: **Flagsmith CLI, API or MCP server; saves real time; a human approves changes; clear output.**

The challenge panel frames the whole event as four rounds: create a flag, pick a metric, split the traffic, **ship the winner** ("Flagsmith shows the win probability for each version. Roll the winner out with the same flag."). It also promotes a setup prompt that "creates the flag, the metric and the experiment". So the sponsor has already automated rounds 1 to 3. Round 4 is left to a human reading a percentage. GAVEL is round 4, done carefully. That sentence should open the README and the video.

## Blocking issue before any scoring

The rules say: "The main coding and design work must begin after the hackathon starts", "Ideas, notes, sketches and research beforehand are fine", and "The work done during the hackathon is what gets judged" (research file, source S2). GAVEL was built on 18 to 23 Nov, before the 26 Nov 08:00 IST start.

This can disqualify the entry regardless of quality. It is the owner's call, but it must be decided before the window opens:

1. **Ask the organisers directly** (today's webinar, 23 Nov 20:30 IST, or their Discord) whether a prototype built before the window is allowed if disclosed. Recommended first step.
2. If not allowed: treat everything built so far as the spike and research the rules permit, start a fresh repo at 08:00 IST on 26 Nov, and rebuild during the window. The plan, findings, design and decisions carry over; the code is rewritten in the window. Honest, and the commit history matches.
3. Do not present pre-built code as window work. Judges and other entrants can see commit dates, and the rules make it the judged quantity.

Everything below assumes the entry is eligible.

## Criterion by criterion

Scores are a self-check against the scorecard text, not a prediction.

### 1. Use of Flagsmith ("core part? do the flags or experiments do real work?")

Already strong:
- Every number on screen comes from Flagsmith Experimentation (results, exposures, SRM, quarantine), labelled with its source call. GAVEL computes no statistics. PulsePilot, the closest competitor, computes its own z-tests on its own data; FlagForge reads a local JSON file.
- All three Track 02 surfaces, each for its proper job: MCP server for reads, Admin API for refresh, rollout and complete, CLI for seeding and the default-weight fix. The Python SDK drives the simulated traffic.
- Five platform behaviours reproduced on Flagsmith 2.295.2 with scripts and logs (docs/SPIKE.md); one is the post-completion SRM case that Flagsmith's parked draft fix #8798 does not cover.

Gaps and upgrades:
- **Flags do no work inside GAVEL itself.** The track is "AI Agents *and* Feature Flags". Upgrade A: put GAVEL's own powers behind Flagsmith flags in a control environment: `gavel_actions_enabled` (kill switch: off means observe and propose only, approvals are refused with a clear message), `gavel_cleanup_pr` (PR step on or off), `gavel_model_explanations`. The console shows "agent controls, from Flagsmith". In the video, flipping the kill switch in Flagsmith's own dashboard and watching the Approve button lock is a ten-second beat that answers "do the flags do real work" in the most literal way. Cost: about half a day.
- Upgrade B: a "Flagsmith surfaces used" strip in the README with one line per surface and the file that calls it.

### 2. Impact ("real problem? would a developer or team actually use it?")

Already strong: the problem is concrete and verifiable on Flagsmith itself (results are never computed unless asked, completing does not change serving, the default-weight reset silently disables the SRM check). The refusals stop a real mistake: shipping a 97% "winner" from a broken split.

Gaps and upgrades:
- **Real PR, not a local branch.** A judge believes impact when they click a real GitHub PR that deletes losing code. Needs the public `gavel-demo-storefront` repo (owner approval pending). Highest value for lowest cost.
- **Measured time saved, never invented.** Upgrade C: show on the done state the approval time and the gaps to the verified completion and the cleanup diff, computed from decision-log timestamps (built; see docs/MEASUREMENTS.md). Next to it, the manual checklist from `docs/DEMO.md` (ten steps, including waiting out the 5-minute refresh limit and coming back to finalize). Steps and real measured seconds, no estimated hours.
- Upgrade D, optional: point GAVEL at Flagsmith Cloud as well as self-hosted. Whether Experimentation is available on Cloud for this beta is unverified; check before promising it.

### 3. Creativity ("new idea, or a familiar idea somewhere new?")

Already strong: almost every Track 02 entry found automates *setup*. GAVEL automates the *stop* and, unusually, is built to say no. Plain-English policy compiled into thresholds, with the engine's check-by-check trace on screen, is not in any repo found.

Upgrade: make "correct about not acting" the climax of the video, not a side beat (see video plan). The console now shows the six checks in order with the deciding one highlighted, which makes the refusal legible at a glance.

### 4. Demo video ("clearly shows the problem, what you built, how Flagsmith fits in")

This is where the owner got lost opening the link, so it is the biggest risk. Plan for 2:50 to 3:00:

| Time | Beat | What carries it |
|---|---|---|
| 0:00 to 0:18 | The problem: rounds 1 to 3 are automated, round 4 is a person staring at "96%". Three short lines on screen. | Motion graphics, no UI |
| 0:18 to 0:32 | The promise: GAVEL, one line, the six-stage flow from the console's top band animating in. | Motion graphics |
| 0:32 to 1:20 | Hero: checkout_cta crosses 95%, the six checks tick through, the approval card shows the exact calls, approve, split bar flips to 100% bold, completed, cleanup PR. | Real UI, spotlight on one element at a time |
| 1:20 to 1:55 | The climax, per the playbook's "proof" beat: pricing_banner reads 97.5%. A naive agent would ship it. GAVEL refuses: Flagsmith's own split check p = 1e-5. Then onboarding: too few users, waits. | Real UI plus a short animated "naive vs GAVEL" split |
| 1:55 to 2:15 | Policy is plain English: edit "14 days" to "2 minutes", compile, search_ranking gets a stop proposal. | Real UI and terminal |
| 2:15 to 2:40 | How Flagsmith fits: animated architecture, revealed along the real flow: MCP reads, API writes, CLI seed, SDK traffic, plus the kill-switch flag (if Upgrade A ships). Real numbers: tests passing, three platform findings. | Motion graphics |
| 2:40 to 3:00 | Close: logo, repo URL, held still. | Brand mark |

Voice: ElevenLabs, sampled from two or three voices on the opening lines before generating everything (playbook rule). Captions on. "Simulated traffic" stays visible in every UI shot.

## Track 02 checklist

| Judges look for | Where GAVEL shows it | Upgrade |
|---|---|---|
| CLI, API or MCP | MCP for reads, Admin API for writes, CLI for seeding | B: name each in README and video |
| Saves real time | Approve to completion confirmed in 0.621 s, real PR open at 7.914 s, in one measured run (evidence/run-checkout_cta-p4.md); replaces a ten-step manual routine | C: measured timings on screen |
| A human approves changes | Named approval of the exact calls; nothing runs before it; refusals are never approvable | A: kill switch flag makes the human control explicit |
| Clear output | Console rewritten around "what is happening, why, who acts next"; check trace; readable decision log; PR description | Real pushed PR |

Approval gates are now table stakes: every Track 02 repo found has one. GAVEL's edge is what it refuses, that it reads only Flagsmith's numbers, and that it finishes the lifecycle (complete, finalize, cleanup PR) crash-safely.

## Ranked to-do (after the eligibility decision)

1. Decide eligibility (owner, before 26 Nov 08:00 IST).
2. Approve the public demo repo, so the PR is real.
3. Upgrade A: agent controls as Flagsmith flags, with the kill-switch beat.
4. Upgrade C: measured timings on the done state.
5. Video, per the plan above.
6. Upgrade B: Flagsmith surfaces section in README.
7. Re-run the competitor searches after 26 Nov (queries listed in the research file).
