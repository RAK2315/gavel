# Submission form answers (copy and paste)

Form: https://www.wemakedevs.org/hackathons/flagsmith/submit. Deadline 29 Nov 2026, 8:00 PM IST. The rules allow more than one track; each is judged separately.

Every number below is measured (source in docs/MEASUREMENTS.md) or Flagsmith's own output from a recorded run. Fill the two bracketed items before submitting.

---

## Part 1: Project details

**Project title**

GAVEL

**Which tracks are you entering?**

Track 02 (AI Agents and Feature Flags) and Track 03 (Build on Open Source Flagsmith). Track 01 is optional: see "Track 1" below for the answer if you choose it.

**Demo video**

[YouTube or Loom link, public or unlisted, under 3 minutes]

**GitHub repository**

https://github.com/RAK2315/gavel

**Live demo or deployment**

Leave blank. (Judges can run the recorded replay with no setup: `make judge` in the README.)

**What did you build, and what problem does it solve?**

GAVEL won't let you ship a winner Flagsmith's own data can't back.

The problem: on Flagsmith 2.295 the completion dialog pre-selects the leading variant, and the sample ratio mismatch (SRM) check, which tells you the traffic split is broken, returns no value for an experiment set up the usual way: creating an experiment sets the flag's default variant weights to 0, and the check reads its expected split from them. In our reproduction an experiment read 97.06% chance to win with srm_p_value null and no warning. So the leader gets pre-selected and nothing has checked the split it came from.

What GAVEL does: it watches every running experiment, reads Flagsmith's results, and runs a stopping policy written in plain English, checked in a fixed order. It refuses an experiment whose split check fails or is missing, or that has too few users, and a refusal has no Approve button. When it refuses because the weights are 0, it names the cause and shows the one Flagsmith CLI command that fixes it (it never runs it). When the data is sound and a variant crosses the threshold, it proposes the exact Flagsmith call (complete with a rollout decision) and how to reverse it. A named person approves in the console or by commenting /approve on the GitHub issue GAVEL opens. Then it completes the experiment, confirms by reading Flagsmith back, and opens a pull request that deletes the losing code. Its own write power sits behind a Flagsmith flag that a person can turn off.

Who uses it: a team running Flagsmith experiments that wants each winner shipped quickly but only on data Flagsmith itself can vouch for, with a human approving every change. No model decides anything: the policy is evaluated by plain code, and every number on screen is labelled with the Flagsmith call it came from.

**Which parts of Flagsmith did you use?**

- Experimentation (multivariate flags, metrics, experiments, results with chance to win, lift and credible interval, SRM, quarantined identities, complete with rollout_decision).
- Flagsmith MCP server: every read (list_experiments, get_experiment, get_experiment_results, get_experiment_exposures).
- Admin API: results and exposures refresh, complete with a rollout decision, and the flag's default weights for the setup check.
- Flagsmith CLI 2.0: seeding flags and keyed variants, restoring default weights, and the exact fix and undo commands GAVEL shows.
- Python SDK 6.5.1: simulated traffic (identity flags, exposure events, conversion events).
- A feature flag, gavel_actions_enabled, as GAVEL's own off switch, read before every step and failing closed.
- Self-hosted Flagsmith 2.295.2 with Docker compose, and the same code verified on Flagsmith Cloud.

---

## Part 2: Track details

**[Track 2] How does your agent work with Flagsmith?**

It uses the MCP server, the Admin API and the CLI. Reads go through Flagsmith's MCP server; the MCP server has no tools to refresh or complete an experiment, so those two writes go through the Admin API; setup and the fix commands use the CLI.

The job: watch every running experiment, decide against a written stopping policy, refuse when Flagsmith's own data cannot back a result (failed or missing SRM, too few users, quarantined identities), and when there is a real winner or loser, close the experiment out: complete it with a rollout decision, confirm it took effect, and open a cleanup PR deleting the losing code.

Where a human approves: before any write. GAVEL raises a proposal showing the verdict, Flagsmith's numbers, the exact call (POST .../complete/ with the rollout decision) and how to reverse it. A person approves in the console, from the CLI, or by commenting /approve on the GitHub issue GAVEL opens (only listed GitHub logins can). Before every step the executor checks for a live approval and that the Flagsmith flag gavel_actions_enabled is on; turning that flag off in the dashboard locks approvals and stops a run at its next step. A refusal can never be approved. Other agents can call GAVEL's read-only MCP tool, evaluate, before they act; it always answers may_ship: false.

Time saved, measured from the decision log (one run each): approval to the winner served and confirmed in Flagsmith in 0.621 s, cleanup PR open on GitHub at 7.914 s; approved by GitHub comment, 2.086 s and 11.095 s; on Flagsmith Cloud, 2.528 s and 11.690 s. By hand it is a ten-step routine, including a 5-minute refresh limit and a second visit for final results. [Manual routine, timed once: X min. If not timed, delete this sentence.]

**[Track 3] How did you build on self-hosted Flagsmith?**

Flagsmith 2.295.2 runs with Docker compose (images pinned by digest), alongside Flagsmith's MCP server container and the CLI container. `make setup` starts it, creates the organisation, project and Organisation API key, and seeds six demo experiments with simulated traffic; `make reset` rebuilds the demo.

What we built around it: a developer tool, GAVEL, that sits next to self-hosted Flagsmith and does the job after an experiment starts: a web console, a CLI with --json and exit codes for scripts and CI, a GitHub approval path, a read-only MCP tool for other agents, and a setup check that spots when Flagsmith's SRM check cannot run.

Building on self-hosted let us read the platform closely: we reproduced five behaviours of Experimentation on 2.295.2, each with a script and its log in spike/repro/, and filed two of them upstream (Flagsmith/flagsmith#9128 and #9129). GAVEL is built to respect them, for example treating a missing SRM value as a refusal.

How another developer reuses it: clone, `make setup`, `make dev`. Or `make judge` to see a recorded real run with no Docker, no account and no keys. The policy is a plain-English file (policy/policy.md) a team edits to its own thresholds. The same code also ran unchanged against Flagsmith Cloud (scripts/seed_cloud.py, docs/VERIFICATION.md).

**[Track 1, only if entered] Walk us through your experiment**

Hypothesis: bolder checkout button copy raises completed checkouts.

Variants behind the multivariate flag checkout_cta: control, bold and subtle. Split: 33% bold, 33% subtle, control takes the remaining 34%, at a 100% rollout. Metric: checkout_completed, an occurrence metric from conversion events sent with the Python SDK (track_event), with exposures from track_exposure_event.

Traffic is simulated: synthetic identities through the official SDK, with fixed conversion rates per arm as inputs (control 10%, bold 15%, subtle 10.5%). The console labels it simulated everywhere.

Results in one recorded run (Flagsmith's numbers, as_of 2026-11-26 16:10 UTC): bold 68 conversions from 450 users, subtle 42 from 400, control 45 from 450. Bold had a 97.0% chance to beat control, lift +51.1% with a 95% interval of -2.3% to +104.6%; subtle 59.3%. SRM p was 0.21, so the split was healthy, and no identities were quarantined. GAVEL proposed shipping bold, a person approved, and Flagsmith now serves bold to everyone. One honest caveat: the interval still crosses zero; our policy ships on chance to win at 95%, and that threshold is a team choice written in policy.md. After completion, Flagsmith's final results reported no SRM value at all (finding 3, part of what we filed as #9128).

**[Track 1, only if entered] Experiment results screenshots**

Take up to three screenshots of the experiment's results page in the Flagsmith dashboard (the Cloud project gavel-cloud-check has a completed checkout_cta experiment with results). JPG or PNG, up to 5 MB each.

**[Track 4]** Not entered.

---

## Part 3: Feedback (addressed to Flagsmith, British English)

**What did you like about Flagsmith, and what would you improve?**

What worked: Experimentation's results are genuinely usable by a program. Each response carries chance to win, lift with a credible interval, raw counts, the SRM p-value, quarantined identities and an as_of timestamp, so an agent can act on Flagsmith's own numbers without computing anything. Completing with a rollout decision in one call is a clean design: it ends the experiment and serves the decision to everyone. The MCP server covered every read we needed, the CLI's --json output made scripting easy, and self-hosting 2.295 with Docker compose was straightforward. The same code ran on Flagsmith Cloud with no changes.

What got in the way: srm_p_value comes back null when the flag's default weights are 0, which creating an experiment sets, and always after completion; with no reason given, a null reads like "no problem" (we filed #9128). Completing does not compute final results, while the docs say they are frozen as final; the final numbers only appear after another refresh, subject to the 5-minute limit (#9129). The MCP server has no tools for refreshing or completing an experiment, so an agent has to switch to the Admin API for those. On Cloud, environment defaults use v2 feature versioning, so a direct feature-state update that works self-hosted is refused there.

What we'd want next: a reason field next to a null srm_p_value, final results computed on completion, a webhook or event when results finish computing, and MCP tools for refresh and complete, gated behind explicit approval.
