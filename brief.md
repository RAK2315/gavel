# Brief: GAVEL, the agent that closes experiments

> Planning document, kept as the record of how GAVEL was designed. Numbers in it are targets or estimates made while planning, not measurements, and some describe behaviour that later changed (Flagsmith 2.295, the removed model path). Current behaviour: README.md and docs/. Measurements: docs/MEASUREMENTS.md.

> Name is a placeholder the architect may change. It means the thing that renders and executes a verdict. One-liner: "Flagsmith tells you which version is winning. GAVEL is what actually calls it, and asks you first."

## Event

- **Name / link:** Toggle Wars: The Flagsmith Experimentation Hackathon, https://www.wemakedevs.org/hackathons/flagsmith
- **Format:** sponsor
- **Track:** Track 02, "AI Agents and Feature Flags", $1,000 cash. Track brief verbatim: *"Build an agent or a tool that works with Flagsmith for you, like setting up experiments from a prompt."*
- **Track 02 judge bullets (verbatim):** Flagsmith CLI, API or MCP server · Saves real time · A human approves changes · Clear output
- **Global scorecard (verbatim, no weights published):** 1. Use of Flagsmith, "Is Flagsmith a core part of the project? Do the flags or the experiments do real work?" 2. Impact, "Does it solve a real problem? Would a developer or a team actually use it?" 3. Creativity, "Is the idea new, or does it take a familiar idea somewhere new?" 4. Demo video, "Does the video clearly show the problem, what you built and how Flagsmith fits in?"
- **Prize category targeted:** Track 02 only. Do not hedge across tracks.
- **Deadlines:** build opens Nov 26 2026 08:00 IST; submissions close Nov 29 2026 20:00 IST. Webinar with the Flagsmith team Nov 23 21:30 IST.
- **Time budget:** ~84 hours wall clock, solo, minus sleep. Treat as **hard**. Realistic working budget: 35–45 hours.
- **Team:** 1 (solo).
- **Hard constraints:**
  - Flagsmith must be a core part of the project (organiser's stated requirement).
  - AI tools are allowed, but the builder must be able to understand and explain what was built. Source: event page.
  - Submittables: GitHub repo, README, demo video.
  - Experimentation is in **beta**; Flagsmith's own marketing references Enterprise plans for it. Access must be verified before anything else is built.

## Problem

- **User (named group):** the engineer or platform/growth lead who owns feature flags and running A/B tests in a product team, the person with the Flagsmith dashboard open.
- **Pain, concretely:** Starting an experiment is now a 60-second job: Flagsmith ships both an official MCP server and a one-paste setup prompt for coding agents. Finishing one is still entirely manual and therefore does not happen. Nobody is on call for a running experiment. Four failure modes follow:
  1. **Tests run past their decision point.** The result crossed the threshold on Tuesday; the flag is still at a 50/50 split in March.
  2. **Broken tests collect garbage for weeks.** Sample ratio mismatch and quarantined identities are *displayed* by Flagsmith, but nothing acts on them, so a two-week test can be invalid the whole time and nobody notices.
  3. **Losers are never rolled back.** The losing variant keeps serving a share of real users indefinitely.
  4. **The flag becomes permanent debt.** The losing code branch stays in the repo forever.
- **Evidence:**
  - Flagsmith's statistics documentation explicitly does **not** cover when to stop an experiment or recommended run times, there is no stopping rule anywhere in the product. (https://docs.flagsmith.com/experimentation/statistics)
  - Flagsmith itself names stale-flag cleanup as a problem worth solving, in its own MCP server announcement. (https://flagsmith.com/blog/flagsmith-mcp-server)
  - Flagsmith's product-experimentation guidance stresses that a goal without a metric attached is just an opinion, their own framing of experimentation discipline. (https://www.flagsmith.com/blog/product-experimentation-framework)
  - **Assumption, not sourced:** the dollar or hour cost of unfinished experiments to a typical team. **Do not invent a figure.** Argue this qualitatively and let the demo carry it. A fabricated statistic in the README or video is a bigger risk than an absent one.

## Idea

One sentence: **An always-on agent that is on call for every running Flagsmith experiment, it reads Flagsmith's Bayesian results on a loop, applies a stopping policy written in plain English, detects broken experiments, and proposes exactly one action per experiment behind a human approval gate; on approval it completes the experiment, rolls the winner to 100%, and opens a PR deleting the losing branch.**

## Requirement fit

Flagsmith is not a dependency of this project; it is the substrate. The agent has no inputs and no outputs without it.

**What the agent reads from Flagsmith:** `list_experiments`, `get_experiment`, `get_experiment_results` (lift, 95% credible interval, chance to beat control), `get_experiment_exposures` (per-variant counts, quarantine counts).

**What the agent writes to Flagsmith:** `POST /api/v1/environments/{env_key}/experiments/{id}/complete/` to end an experiment, multivariate option weights to roll the winner to 100%, rollout percentage adjustments, and `update_experiment` to record the decision in the hypothesis field.

**Removal test, two versions, both pass:**
- *Remove Flagsmith entirely:* there is no multivariate serving, no deterministic identity bucketing, no exposure/conversion joining, no posterior, and no complete endpoint. The agent has nothing to read and nothing to act on. You would have to rebuild an A/B platform first.
- *Remove only the Bayesian engine, substitute a frequentist one:* **the agent becomes statistically invalid.** Flagsmith's docs state the Bayesian approach is safe to check whenever you like and that peeking does not inflate the error rate the way repeated p-value checks do. A continuously polling autonomous agent is legitimate *because* the engine is Bayesian. On a frequentist platform the same design is a p-hacking machine. This is the sharpest form of the test and it should be said out loud in the video.

## USP

- **Nearest real prior art (named, linked):**
  1. **Flagsmith's own official MCP server**, https://docs.flagsmith.com/integrating-with-flagsmith/mcp-server, ~60 tools covering `create_experiment`, `create_metric`, multivariate options, and `get_experiment_results`.
  2. **Flagsmith's own coding-agent setup prompt**, https://docs.flagsmith.com/experimentation/set-up-with-a-coding-agent, creates the flag, the metric and the experiment and writes the variant code, after the human approves.
  3. **RouteSmith AI**, https://github.com/Deepak-Kambala/RouteSmith, a Toggle Wars submission already public, targeting Track 01.
- **What we do that they do not:** 1 and 2 are both *setup*. They end the moment the experiment starts. Neither reads results, decides anything, stops an experiment, or cleans up after it. GAVEL starts where both of them stop. It is the second half of a lifecycle whose first half the sponsor has already automated.
- **Why other teams on this track will not have it:** the track's own example sentence points every team at the setup half. The obvious submission is a chat box that creates an experiment, which is the sponsor's shipped product, rebuilt worse. Expect the field to cluster there.

## Hero moment

**The beat:** an experiment's chance-to-beat-control crosses 95% live on screen. The agent raises an approval card showing the verdict, the lift with its credible interval, the exposure counts, and the exact API calls it intends to make. One click. Traffic visibly flips to 100% on the winning variant, the experiment closes, and a GitHub PR appears deleting the losing code branch.

**When:** must land inside the first 60 seconds of the demo video. This requires the demo to open on a pre-seeded experiment already near threshold, plus a "fast-forward" control on the traffic simulator. Build that control deliberately; do not rely on waiting.

## Showpiece

- **The hardest real technical thing:** a policy engine that evaluates natural-language stopping rules against live Bayesian posterior state, with guardrails and an auditable decision record, and that is correct about *not* acting. Refusing to call an experiment that has not cleared Flagsmith's data-sufficiency floors (every arm needs at least 50 identities; conversion metrics also need at least 5 conversions) is harder and more impressive than calling one that has.
- **One-sentence plain explanation:** "It watches the numbers Flagsmith produces and knows when they are good enough to act on, and when they are not."

## Demo journey (draft)

1. Cold open on the control room: four experiments listed, each with status, verdict and the agent's current recommendation. One is already close to threshold. (0:00–0:10)
2. Traffic ticks in. The near-threshold experiment crosses 95%. **HERO MOMENT**, approval card rises with verdict, lift, credible interval, exposures, and the planned API calls. (0:10–0:35)
3. Approve. Traffic flips to 100% on the winner, experiment closes, PR opens deleting the loser's branch. (0:35–0:55)
4. Cut to the broken experiment: SRM warning fires, the agent's recommendation is **do not act, investigate**, show it refusing. This is the credibility beat. (0:55–1:20)
5. Cut to the underpowered experiment: below the 50-identity floor, the agent says *not enough data*, not *inconclusive*. Show that it knows the difference. (1:20–1:40)
6. Show the policy file: plain English rules ("stop at 95%", "never run longer than 14 days", "kill immediately if the guardrail metric drops"). Edit one, show the recommendation change. (1:40–2:10)
7. Show the decision log / audit trail: every proposal, who approved it, what was called. Tie back to the Track 02 bullet "a human approves changes". (2:10–2:30)
8. Close on the manual-versus-agent time comparison. Tie to "saves real time". (2:30–2:50)

## Visual concept

- **2D.** This is an operations console, not a 3D scene. Fighting for 3D here would cost time and look gimmicky against the subject matter.
- **Style direction:** incident-response and trading-desk surfaces, Linear's density and restraint, Grafana's status-at-a-glance rows, Vercel's observability panels. Dark, dense, monospace for numbers, colour used only for verdict state.
- **Assets likely needed:** posterior distribution curves rendered live (the two Beta curves separating is the single most legible visual of the whole concept), a per-variant exposure bar with the quarantine slice visible, a traffic-split bar that animates when the rollout flips, verdict chips (winning / losing / inconclusive / insufficient data / invalid), and an approval card component. No stock imagery, no illustration, no emoji.
- **Non-negotiable visual rule:** every statistic shown on screen must be labelled with its source as `flagsmith:get_experiment_results`. This is both a credibility device for the judges and a direct answer to criterion 1.

## Enabling tech (candidates only, the architect decides)

- **Flagsmith instance:** self-hosted via Docker Compose using Flagsmith's own Postgres as the warehouse is the documented path for trying Experimentation, with SDK events posted to `/api/v1/events`. Flagsmith Cloud is the alternative if beta access is granted. **Verify before building.**
- **Flagsmith control plane:** official MCP server (hosted `mcp.flagsmith.com`, or self-hosted container, or stdio via `uvx`), the Admin API directly, and/or the CLI (`flagsmith api <path>`, `--input -` for a JSON body). The track rewards using these; using more than one is defensible, using none is fatal.
- **Auth:** Organisation API key in the `Authorization` header, note the `Api-Key` prefix is required for headless agents. Stdio mode supports API keys only.
- **Event-sending SDK:** needs a version new enough to send experimentation events, JS/React `@flagsmith/flagsmith` 12.4.0+, Python `flagsmith` 6.3.0+, Node `@flagsmith/nodejs` 9.1.0+, Go v5.3.0+, Java 8.2.0+, Flutter 6.2.0+.
- **Agent runtime:** an LLM for policy interpretation and decision narration. The decision itself should be deterministic code reading Flagsmith's numbers, with the LLM translating the policy and writing the explanation. Do not let the model compute or invent statistics.
- **Cleanup PR:** GitHub API or `gh` CLI.
- **Frontend:** whatever renders dense real-time panels fastest for a solo dev.

## Feasibility

- **Riskiest bet:** that Experimentation is reachable at all on a free/self-hosted instance, and that `get_experiment_results` returns populated results on a cadence fast enough to demo. The MCP docs state `get_experiment_results` and `get_experiment_exposures` **return null until computed**, the computation cadence is unknown and is the single biggest unknown in this build.
- **2-hour spike that would prove it:** stand up Flagsmith via Docker Compose, create a multivariate flag, a metric and an experiment, fire ~200 synthetic identities with exposures and conversions at `/api/v1/events`, then poll `get_experiment_results` until it returns non-null. Record how long that takes. **If results never populate, the entire idea is dead and must be known on day one, not day three.**
- **Second spike (1 hour):** confirm the `complete/` endpoint and multivariate weight writes work against that instance with an Organisation API key.

## Impact

- **Who benefits:** any team running experiments on Flagsmith. Every one of them currently has an unowned decision step.
- **How much:** **estimate, not sourced.** Argue it as: the setup half is already automated to seconds; the finish half is unowned, so the time cost is not the minutes of clicking but the days or weeks an experiment runs past its decision point and the permanent code debt left behind. Demonstrate it with a side-by-side in the video rather than asserting a number.

## Surprise

A typical Track 02 team builds a chat interface that creates an experiment from a prompt, the track's own example sentence. That is the sponsor's shipped product. GAVEL inverts it: the agent that shuts experiments down rather than the one that spins them up, and it refuses to act as often as it acts. An agent whose most impressive demo beat is **declining to do something** is not what judges will see from anyone else that weekend.

## Red team results

1. **Three other teams picked this track. What do they build, and do we still win?**
   - *Setup chatbot:* we win on Creativity (they rebuilt the sponsor's product) and on Use of Flagsmith depth (they call create, we call the full lifecycle including results and complete).
   - *Slack digest bot posting results:* we win on agency, they report, we decide and act, with a real approval artefact. Their "human approves" bullet is unaddressed.
   - *"AI suggests what to test" hypothesis generator:* we win hard on criterion 1, delete the Flagsmith call from their project and an LLM brainstorm tool survives. Delete it from ours and there is nothing left.
   - *Where we could still lose:* a setup agent built beautifully with a better video. **Mitigation: the video is 25% of the scorecard. Budget real hours for it, do not record it at 3am on the 29th.**
2. **Judge's first skeptical question:** *"Your traffic is simulated, so your results are fake."* Answer: the agent never touches traffic. It reads Flagsmith's own computed posteriors and acts on them. Simulated identities versus real identities changes nothing about the decision loop being demonstrated, the loop is the product. Show the simulator openly and labelled, with the statistics visibly sourced from Flagsmith. *Second question:* "Is this a cron job with an LLM?" Answer: show it refusing to act on insufficient data and on SRM, which a cron job cannot do.
3. **Removal test:** passes in both forms. See Requirement fit.
4. **One-sentence explanation to a non-technical judge:** "Flagsmith tells you which version won. This is the thing that actually acts on it, and asks you first."
5. **Hero moment inside 60s:** yes, by construction, pre-seeded near-threshold experiment plus a fast-forward control. This is a build requirement, not a recording trick.
6. **Impact claims sourced or labelled:** yes. The stopping-rule gap and the stale-flag framing are sourced. The cost-of-delay argument is explicitly labelled an estimate and carries no invented number.

## Rejected

The architect must not revive these.

- **Chat-to-create-an-experiment**, the sponsor's own shipped product (MCP server + setup prompt). Zero on Creativity.
- **Slack/Discord bot posting scheduled result digests**, no agency, no real approval gate.
- **A prettier Flagsmith experiments dashboard**, not an agent; competes with the sponsor's UI instead of extending it.
- **"AI suggests what to A/B test"**, thin wrapper; the Flagsmith dependency is removable.
- **Synthetic traffic swarm as the product**, already published by a competitor, and it is the obvious solve. Necessary here as a *component*, worthless as the idea.
- **Adaptive multi-armed bandit reweighting during a running experiment**, scored highest of everything considered (71/75) but **gated and almost certainly blocked**: Flagsmith's docs state that while an experiment runs, its flag configuration and variations are locked and only rollout percentage stays editable, and deliberate reweighting would trip the sample-ratio-mismatch check that fires on a one-in-a-thousand imbalance. If it were possible it would also invalidate the experiment's own results. **Only revisit as a bolt-on if a spike proves weights are writable mid-experiment, and never as the spine.**
- **Flag debt collector as the whole product**, strong impact but it is about flags, not experiments, at an event named for Experimentation. Fold the cleanup PR into GAVEL instead.
- **Toggle Wars Arena (two LLM agents duel, loser's code deleted)**, highest creativity and demo scores of anything considered (57/75 overall) but fails criterion 2: no developer would actually use it. Kept on record because if the build collapses, this is the entertaining fallback.
- **LLM app that A/B tests its own prompts**, prior art, already published by RouteSmith.

## Open questions

1. **Does the event allow building before Nov 26 08:00 IST?** The event page covers dates, eligibility, tracks, prizes and judging, but states **no pre-build policy, no repo visibility requirement, no team size cap, no submission process, no video length limit, no licensing terms and no disqualification rules.** WeMakeDevs' general terms say individual hackathons may add rules published on the event page. **This must be asked in the Discord or at the Nov 23 webinar before any code is written.** Assume the strict reading until answered: all project code committed inside the window.
2. **Where is the submission actually made**, the WeMakeDevs platform, Devpost, or a form? Not stated on the event page.
3. **Must the repo be public at submission?** Not stated. Judges must be able to read it, so a private repo has to be made public or shared with judges before the deadline. Confirm the mechanism.
4. **Is there a demo video length limit?** Not stated. Target 2–3 minutes regardless.
5. **Can a free Flagsmith Cloud account use Experimentation during the beta,** or is self-hosting the only path? Decides the day-one setup.
6. **What is the computation cadence for `get_experiment_results`?** Determines whether the hero moment can be shown live or must be staged with a longer run.
7. **Does the Nov 23 webinar announce anything that changes the rules or the scoring?** Attend it.
