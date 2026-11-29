# Demo video script (target 2:45, hard limit under 3:00)

The submission form says "Under 3 minutes, on YouTube or Loom, public or unlisted. Show the problem, what you built, and how Flagsmith fits in." The video serves every track entered (02 and 03, and 01 if chosen), so it shows the agent and the human approval (Track 02), and self-hosted Flagsmith plus reuse (Track 03).

The refusal opens the video, because it is the part nobody else does. The happy path comes second, as restraint. Every number spoken must match the take it is spoken over: before generating the voice-over, replace each bracketed number with what the console showed in the recorded segment. "Simulated traffic" stays visible in every UI shot.

Recorded in segments, 1920x1080 at 30 fps, one Chrome window (console tab, Flagsmith dashboard tab, GitHub tab). Motion graphics between and over the UI segments: clean, dark, one idea per frame, the console's own colours (verdict green, refusal amber, losing red, simulated magenta). No live coding-agent run on camera: segment 8 uses the recorded run in `evidence/referee-run/`.

Voice: 375 words, about 2:40 at 140 words a minute (an estimate: time the generated track). Sample two or three voices on the first two lines before generating the rest. Time the full voice track before editing: if it runs past 2:50, cut the lines marked (cut first).

## Before recording

1. Start Claude Code with `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`, or run the stack in your own terminals, so nothing is stopped mid-take.
2. `bash scripts/reset-demo.sh`. It closes old demo PRs and issues and prints `hero take ready at HH:MM:SS` (Flagsmith's next allowed refresh).
3. Open http://localhost:8010. Check six rows: `checkout_cta` inconclusive, `pricing_banner` invalid, `signup_form` invalid (split never checked), `onboarding_tooltip` insufficient data, `search_ranking` inconclusive, `exit_popup` losing (with a proposal).
4. `gavel_actions_enabled` is on (the top bar says "actions on"). `.env` has `GAVEL_GITHUB_APPROVERS` and `DEMO_APP_REMOTE` set, so proposals open GitHub issues.
5. For segment 3: press "+400" on `checkout_cta` 15 to 30 s before the ready time, so the next refresh includes the new identities. Have the GitHub issue list of `gavel-demo-storefront` open in a tab.

A failed hero take costs one reset plus the 5-minute refresh limit. Segments 1, 2, 4, 5, 6, 7, 8 and 9 do not need a reset.

## Segments

### 1. The hook: a 97% winner nobody checked (0:00 to 0:18)
- **Motion:** a Flagsmith-style completion dialog animates in, with the leading variant pre-selected and "97%" beside it. A thin line labelled "split check" draws underneath, then reads "null". Caption: "Flagsmith 2.295, our reproduction (spike/repro/f1)".
- **Cut to the UI:** `pricing_banner` in the console.
- **Voice:** "This experiment reads ninety-seven percent chance to win, and Flagsmith's completion dialog would pre-select it. But on this release, the check that the traffic split is healthy comes back empty for an experiment set up the usual way. Nothing has checked where this winner came from."

### 2. GAVEL refuses, twice (0:18 to 0:44)
- **Screen:** the refusal panel. Spotlight the two numbers side by side, then "No Approve button exists for a refusal", then the check trace with the split check marked "decided here".
- **Voice:** "GAVEL is that check. Here the split check runs and fails: p is [3.5e-5], because the simulated control arm drops a third of its exposure events. GAVEL refuses, and a refusal has no approve button."
- **Screen:** select `signup_form`. Spotlight "split never checked", then the setup check box and its command.
- **Voice:** "This one was set up the usual way, so Flagsmith never checked its split. GAVEL refuses that too, says why, and shows the one command that fixes it. It never runs it for you."

### 3. The real winner, approved where you work (0:44 to 1:16)
- **Screen:** select `checkout_cta`. At the refresh, the chip turns `winning` and the approval card docks on the right.
- **Voice, at the card:** "When the data is sound, GAVEL proposes. Bold reads [96.8] percent. The card shows the rule that fired, the checks that passed first, the one Flagsmith call it will make, and how to reverse it."
- **Action:** split screen with the GitHub issue GAVEL opened for this proposal. Comment `/approve`. Within a few seconds the console shows "Approved by @<login> (GitHub)". Fallback if GitHub is slow: type a name and press Approve in the console.
- **Point at:** the split bar flipping to 100% bold; the decision log rows; the cleanup PR on GitHub.
- **Voice:** "One approval, from GitHub, by a login GitHub has verified. The winner goes to every user, the experiment closes, and the losing code is deleted in a pull request."

### 4. What it does alone, and where it stops (1:16 to 1:26)
- **Screen:** select `onboarding_tooltip`. Spotlight the per-variant users column.
- **Voice:** "Too few users here, so GAVEL waits. Watching, checking and refusing, it does on its own. Anything that writes, it stops and asks."

### 5. The human's off switch (1:26 to 1:42)
- **Screen:** split screen. Left, the Flagsmith dashboard, environment "gavel control", flag `gavel_actions_enabled`. Right, GAVEL with `exit_popup`'s rollback card open.
- **Action:** toggle the flag off in Flagsmith. Within one tick the top bar reads "actions off" and Approve locks. Toggle it back on.
- **Voice:** "GAVEL's own power is a Flagsmith flag. Turn it off and approvals lock, and a run in progress stops at its next step. If GAVEL cannot read the flag, it assumes off."

### 6. Measured, not estimated (1:42 to 1:54)
- **Motion:** the done state's timestamps animate in from the console, beside the ten-step manual routine (below). If the owner has timed the manual run, show that single time, labelled "one measured run".
- **Voice:** "From approval to the winner served and confirmed: [0.62] seconds, measured from the decision log. By hand it is ten steps, including a five-minute refresh limit and a second visit for final results."

### 7. How Flagsmith fits, self-hosted and Cloud (1:54 to 2:18)
- **Motion:** the architecture assembles along the real flow: Flagsmith 2.295 self-hosted in Docker, the MCP server for every read, the Admin API for the writes, the CLI for setup and fixes, the Python SDK for simulated traffic, the off-switch flag. A second label: "also verified on Flagsmith Cloud". Then the findings as cards, with the filed issue numbers #9128 and #9129.
- **Voice:** "GAVEL runs on self-hosted Flagsmith in Docker, and we verified the same code on Flagsmith Cloud. Reads go through Flagsmith's MCP server, writes through the Admin API, setup and fixes through the CLI. Building it, we reproduced the platform behaviour GAVEL guards against, and filed two issues upstream."

### 8. Other agents can ask it (2:18 to 2:32)
- **Screen:** the recorded run in `evidence/referee-run/`, labelled "recorded run". A coding agent is asked to ship `pricing_banner`, calls GAVEL's `evaluate` tool, and declines. Then one terminal line: `gavel.cli --json explain pricing_banner`, exit code 20.
- **Voice:** "No model decides anything in GAVEL. But other agents can ask it. Asked to ship this ninety-seven percent winner, a coding agent checked with GAVEL first, and said no."

### 9. Reuse it (2:32 to 2:40)
- **Screen:** the README's setup block: `make setup`, `make dev`, and `make judge`.
- **Voice (cut first):** "One command sets up self-hosted Flagsmith and GAVEL. Or replay a recorded run with no setup at all."

### 10. Close (2:40 to 2:47)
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
- gavel-api stopped: restart it. Reconcile finishes a run that was mid-flight; a failed run waits for a fresh approval.
- A reset where an experiment other than `pricing_banner` fails SRM (Flagsmith's bucketing, seen once): GAVEL refuses it correctly, but reset for a clean take.
- The GitHub `/approve` takes longer than a few seconds: GAVEL polls every 4 s. Approve in the console instead and say "or from the console".
