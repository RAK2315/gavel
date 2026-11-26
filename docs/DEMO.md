# Demo video script (2:50 to 3:00)

The refusal opens the video, because it is the part nobody else does. The happy path comes second, as restraint, not as the headline. Every number spoken must match the take it is spoken over: before generating the voice-over, replace each bracketed number with what the console showed in the recorded segment. "Simulated traffic" stays visible in every UI shot.

Recorded in segments, 1920x1080 at 30 fps, one Chrome window (console tab, Flagsmith dashboard tab, GitHub tab). Motion graphics between and over the UI segments: clean, dark, one idea per frame, the console's own colours (verdict green, refusal amber, losing red, simulated magenta). No live coding-agent run on camera: segment 8 uses the recorded run in `evidence/referee-run/`.

Voice: about 430 words at a calm pace. Sample two or three ElevenLabs voices on the first two lines before generating the rest.

## Before recording

1. `bash scripts/reset-demo.sh`. It prints `hero take ready at HH:MM:SS` (Flagsmith's next allowed refresh).
2. Open http://localhost:8010. Check five rows: `checkout_cta` inconclusive, `pricing_banner` invalid, `onboarding_tooltip` insufficient data, `search_ranking` inconclusive, `exit_popup` losing (with a proposal).
3. `gavel_actions_enabled` is on (the top bar says "actions on").
4. For segment 3: press "+400" on `checkout_cta` 15 to 30 s before the ready time, so the next refresh includes the new identities.

A failed hero take costs one reset plus the 5-minute refresh limit. Segments 1, 2, 4, 5, 6 and 8 do not need a reset.

## Segments

### 1. The hook: a 97% winner nobody checked (0:00 to 0:22)
- **Motion:** a Flagsmith-style completion dialog animates in, with the leading variant pre-selected and "97%" beside it. A thin line labelled "split check" draws underneath, then reads "null". Caption: "Flagsmith 2.295, our reproduction (spike/repro/f1)".
- **Cut to the UI:** `pricing_banner` in the console.
- **Voice:** "This experiment reads ninety-seven percent chance to win. Flagsmith's new completion dialog would pre-select it. But on this release, Flagsmith's own check that the traffic split is healthy comes back empty for an experiment set up the usual way. So nothing has checked the split this winner came from."

### 2. GAVEL refuses, twice (0:22 to 0:48)
- **Screen:** the refusal panel. Spotlight the two numbers side by side, then the "No Approve button exists for a refusal" line, then the check trace with the split check marked "decided here".
- **Voice:** "GAVEL is that check. Here the split check runs, and fails: p is [3.5e-5]. The simulated control arm drops thirty-five percent of its exposure events. So GAVEL refuses. There is no approve button for a refusal."
- **Screen:** select `signup_form`. Spotlight "split never checked", then the setup check box and its command.
- **Voice:** "This one was set up the usual way, so Flagsmith never checked its split at all. GAVEL refuses that too, says why, and shows the one command that fixes it. It never runs it for you."

### 3. The real winner, approved where you work (0:48 to 1:20)
- **Screen:** select `checkout_cta`. Wait for the countdown. At the refresh, the chip turns `winning` and the approval card docks on the right. The centre shows only the evidence.
- **Voice, while waiting:** "When the data is sound, GAVEL proposes."
- **Voice, at the card:** "Bold now reads [96.8] percent. The card shows the rule that fired, the safety checks that passed first, and the one Flagsmith call it will make: complete, with bold as the rollout decision."
- **Action:** split screen with the GitHub issue GAVEL opened for this proposal (same calls, plus how to reverse each). Comment `/approve`. Within a few seconds the console shows "Approved by @<login> (GitHub)". Fallback if GitHub is slow: type a name and press Approve in the console.
- **Point at:** the split bar flipping to 100% bold; the decision log filling with intent, called and verified rows; the cleanup PR link, then the PR itself on GitHub in `gavel-demo-storefront`.
- **Voice:** "One approval, from GitHub, by a login GitHub has verified. The winner goes to every user, the experiment closes, and the losing code is deleted."

### 4. Not enough data (1:20 to 1:33)
- **Screen:** select `onboarding_tooltip`. Spotlight the per-variant users column.
- **Voice:** "This one has [25 and 19] users per arm. Flagsmith's own floor is fifty, so GAVEL waits, however good a number looks. Watching, checking and refusing, it does on its own. Anything that writes, it stops and asks."

### 5. The human's off switch (1:33 to 1:52)
- **Screen:** split screen. On the left, the Flagsmith dashboard, environment "gavel control", flag `gavel_actions_enabled`. On the right, GAVEL with `exit_popup`'s rollback card open.
- **Action:** toggle the flag off in Flagsmith. Within one tick the top bar reads "actions off" and Approve locks with its reason. Toggle it back on.
- **Voice:** "GAVEL's own power is a Flagsmith flag. Turn it off in the dashboard and approvals lock. A run in progress stops at its next step. If GAVEL cannot read the flag, it assumes off."

### 6. Measured, not estimated (1:52 to 2:08)
- **Motion:** the done state's three timestamps animate in from the console. Beside them, the ten-step manual routine (below) lists itself line by line. If the owner has timed the manual run, show that single measured time, labelled "one measured run".
- **Voice:** "From approval to the winner served and confirmed: [0.62] seconds, and the cleanup PR open on GitHub at [7.9], measured from the decision log. By hand, it's ten steps, including waiting out a five-minute refresh limit and coming back for the final results."

### 7. How Flagsmith fits (2:08 to 2:30)
- **Motion:** the architecture assembles along the real flow. Flagsmith's MCP server for every read, the Admin API for the two writes, the CLI for seeding, the Python SDK for the simulated traffic, and the off-switch flag. Then the findings, one card each: "SRM null on create", "complete takes a rollout decision", "final results lose SRM". Show the filed issue numbers, #9128 and #9129.
- **Voice:** "Reads go through Flagsmith's MCP server, which is read-only for experiments. Writes go through the Admin API, seeding through the CLI. Along the way we reproduced what GAVEL is built around, including one case Flagsmith's own draft fix does not cover. After completion, the final results lose the split check too."

### 8. The part of an AI agent that is allowed to say no (2:30 to 2:47)
- **Screen:** the recorded run in `evidence/referee-run/`, labelled "recorded run". A coding agent is asked to ship `pricing_banner`, calls GAVEL's `evaluate` tool, and declines.
- **Voice:** "No model decides anything in GAVEL. That's the design. But other people's agents can ask it. Asked to ship this ninety-seven percent winner, a coding agent checked with GAVEL first, and said no."

### 9. Close (2:47 to 2:57)
- **Motion:** the GAVEL mark, the line "GAVEL won't let you ship a winner Flagsmith's own data can't back.", the repo URL. Hold for three seconds.
- **Voice:** "GAVEL. It won't let you ship a winner Flagsmith's own data can't back."

## The manual routine (ten steps)

What a person does by hand after an experiment starts, on Flagsmith 2.295. GAVEL does or checks each one.

1. Request a results refresh, at most once every 5 minutes.
2. Read the lift, its interval and the chance to win per variant.
3. Check the SRM value, and that it is not null.
4. Check quarantined identities.
5. Check the data floors per arm (50 identities, 5 conversions).
6. Check guardrail metrics.
7. Decide against a written stopping rule, not against the pre-selected leader.
8. Complete the experiment with the rollout decision.
9. Come back after the refresh limit to get final results.
10. Delete the losing code and the flag lookup, and open the PR.

**To measure (owner, once):** do steps 1 to 10 by hand in Flagsmith's dashboard on a fresh reset, from the moment the experiment crosses 95% to the PR being open. Time it with a stopwatch and record the result in docs/MEASUREMENTS.md as one measured run (n = 1). No estimate is used anywhere until then.

## If something breaks on camera

- Flagsmith or MCP down: the console shows a full-width error and hides numbers. Restart the container, wait one tick.
- The crossing does not happen at the refresh: the fast-forward came too late. Reset and retake.
- gavel-api killed by memory pressure: restart it. Reconcile finishes a run that was mid-flight; a failed run waits for a fresh approval.
- A reset where an experiment other than `pricing_banner` fails SRM (Flagsmith's bucketing, seen once): GAVEL refuses it correctly, but reset for a clean take.
