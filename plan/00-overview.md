# 00 Overview

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

## Problem

Starting a Flagsmith experiment takes seconds, because the MCP server and the coding-agent prompt automate it. Finishing one is manual, so it often does not happen: tests run past their decision point, broken tests collect bad data, losers keep serving users, and dead flag branches stay in the code. GAVEL is the agent on call for every running experiment, from results to cleanup.

## Users and surface

- **Experiment owner** (engineer or growth lead with the Flagsmith dashboard open): uses the GAVEL console in a desktop browser to read verdicts and approve or reject proposals.
- **Reviewer of the cleanup PR**: reads the PR on GitHub.
- No other roles. No auth: the approver types their name on approval, and that name goes into the decision log.

## USP

Verbatim from CONTEXT.md: 1 and 2 are both *setup*. They end the moment the experiment starts. Neither reads results, decides anything, stops an experiment, or cleans up after it. GAVEL starts where both of them stop. It is the second half of a lifecycle whose first half the sponsor has already automated.

## Requirement fit (from brief.md)

Flagsmith is the substrate. GAVEL reads `list_experiments`, `get_experiment`, `get_experiment_results` and `get_experiment_exposures` through the MCP server. It writes `results/refresh/`, `rollout/` and `complete/` through the Admin API, and seeds through the Flagsmith CLI. Remove Flagsmith and there is nothing to read or act on. Swap in a frequentist engine and a continuously polling agent becomes a p-hacking machine.

## Scope rule

A feature is in if it helps GAVEL read Flagsmith's numbers, decide correctly (including refusing), get a human's approval, or carry out and record the approved action. Anything about creating experiments is out.

## Scope cut line

See CONTEXT.md. Out-list: hosted deployment, auth, prompt-to-experiment setup, bandit reweighting, release pipelines, change requests, local statistics, offline fake data.

## Hard constraints

- Every displayed statistic comes from `flagsmith:get_experiment_results` and is labelled with that source.
- No model call decides anything, re-reads the policy at runtime, or sits in the approve and execute path.
- Simulated traffic is labelled as simulated at all times.
- If Flagsmith is unreachable, the UI shows an error state, never cached or invented numbers.
- No project code or commits before the user confirms the build window is open. No push until the user says so. The demo-app repo is created public, only after the window opens.
- No em dashes anywhere.

## Success metric

A recorded run where, inside 60 seconds, a healthy experiment crosses 95%, gets approved, flips to 100% winner, completes, and gets a PR. Within the same video, GAVEL refuses the SRM-broken experiment that reads above 95%, and refuses the underpowered one as `insufficient data`. And `make setup` from a fresh clone reproduces the seeded console.

## Demo journey

1. Cold open on the console: four experiments with status, verdict and recommendation. `checkout_cta` sits at about 91 to 93%. (0:00 to 0:10)
2. Fast-forward simulated traffic, refresh fires, `checkout_cta` crosses 95%. **HERO MOMENT.** The approval card rises with verdict, lift and interval, exposures including quarantined, and the exact planned calls. (0:10 to 0:35)
3. Approve. The traffic bar flips to 100% winner, status reads completed (final results pending until HH:MM), and the PR link appears. (0:35 to 0:55)
4. `pricing_banner`: chance to win above 95% shown side by side with SRM p = 0.00005. Recommendation: investigate, do not act. "The statistics say ship. The agent says the statistics are lying." (0:55 to 1:20)
5. `onboarding_tooltip`: arms below 50 identities. Verdict `insufficient data`, not `inconclusive`. (1:20 to 1:40)
6. Policy file in plain English. Edit one rule, recompile, and the recommendation on `search_ranking` changes. (1:40 to 2:10)
7. Decision log: every proposal, approver, intent, applied call. (2:10 to 2:30)
8. Close on the manual steps versus GAVEL comparison, and the line "Flagsmith will not even calculate the answer unless something asks it to." (2:30 to 2:50)
