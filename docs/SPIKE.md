# Platform findings: Flagsmith Experimentation, self-hosted v2.295.2

Everything below was observed on a running instance, not inferred from source. Each finding has its own reproduction script in `spike/repro/` and the log of the run quoted here in `spike/repro/logs/`. Findings are written as observed behaviour, with no claim about intent.

## Environment

- Image `docker.flagsmith.com/flagsmith/flagsmith:2.295.2`, pinned in `docker-compose.yml` by digest `sha256:48905c66...`. The container's `CI_COMMIT_SHA` is `5369ece3ff3aefbd021d2496f82a7ce0e9cd04d6`, which is the commit GitHub returns for tag `v2.295.2` (`gh api repos/Flagsmith/flagsmith/commits/v2.295.2`).
- Experimentation enabled with `EXPERIMENTATION_ENABLED: 'true'`, events stored in Flagsmith's own Postgres (warehouse body `{"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}}`).
- Traffic from the official Python SDK `flagsmith` 6.5.1: `get_identity_flags`, `track_exposure_event`, `track_event`.
- Every script makes a fresh environment, a flag with `control` plus variants `blue` and `green`, an occurrence metric, and an experiment with rollout 33/33 (control takes the remainder). It deletes the environment when done.

Run any of them from the repo root with the stack up and `.env` filled by `make setup`:

```
uv run python spike/repro/f1_srm_null_while_running.py
```

## Finding 1: creating an experiment sets the default variant weights to 0, and `srm_p_value` is then null

Script: `spike/repro/f1_srm_null_while_running.py`. Log: `spike/repro/logs/f1_srm_null_while_running.txt`.

1. Create the flag and set its environment-default variant weights to 33/33 with `PUT .../featurestates/{id}/`. Read back: `{blue: 33.0, green: 33.0}`.
2. `POST .../experiments/` with `experiment_rollout` 33/33. Read the defaults back: `{blue: 0.0, green: 0.0}`.
3. `POST .../start/`. Still `0.0 / 0.0`.
4. Same steps for a second experiment, then write its defaults back to 33/33 with `PUT`.
5. 300 identities each, refresh, read results.

| Experiment | Defaults when results computed | `srm_p_value` | Arm counts (control / blue / green) | blue `chance_to_win` |
|---|---|---|---|---|
| as_left | 0 / 0, as Flagsmith left them | `null` | 117 / 99 / 84 | 0.9706 |
| restored | 33 / 33, written back after start | 0.107 | 91 / 93 / 116 | 0.8727 |

The `as_left` experiment reads 97.06% chance to win with no SRM value and no warning. The split was never checked. The same behaviour is described in Flagsmith's draft PR [#8798](https://github.com/Flagsmith/flagsmith/pull/8798) ("`srm_p_value` was `null` for every experiment"), which is open, marked "Parked", and not merged as of this run. The first combined run (`spike/verify_v2295.py`, log `spike/verify_v2295_log.txt`) showed the same: `null` with zeroed defaults, 0.370 and 0.326 with restored ones.

## Finding 2: `complete/` requires a rollout decision and writes it to the flag's default for every identity

Script: `spike/repro/f2_complete_requires_rollout_decision.py`.

1. `POST .../complete/` with no body: HTTP 400, `{"rollout_decision":["This field is required."]}`.
2. `POST .../complete/` with `{"rollout_decision": "variant", "rollout_variant": <blue's option id>}`: HTTP 200.
3. The experiment then reads `status: completed`, `rollout_decision: "variant"`, `rollout_variant: <id>`, `experiment_rollout: null` (the rollout override is gone).
4. The flag's environment defaults read `{blue: 100.0, green: 0.0}`.
5. 200 new identities are all served `blue`: `{'blue': 200}`.
6. A second `complete/` returns 400 `{"detail":"Unable to transition experiment status."}`.

With `{"rollout_decision": "control"}` the defaults become `{blue: 0.0, green: 0.0}` and 200 new identities are all served `control` (`spike/verify_v2295_log.txt`).

What it means for GAVEL: one call both ends the experiment and serves the decision to every identity. GAVEL's ship is that single call; there is no separate rollout write.

## Finding 3: final results after completion read `srm_p_value: null`, even when the weights were restored

Script: `spike/repro/f3_final_srm_null_after_complete.py`. This is the case PR #8798's approach does not cover: it reads the expected split from the rollout override, which completion removes.

1. Two experiments with defaults written back to 33/33 after start, 300 identities each, refresh. Both read a normal SRM value.
2. Complete one with a `variant` decision (defaults become 100/0) and one with a `control` decision (defaults become 0/0).
3. Wait for the next allowed refresh (5 minutes from the last one), refresh, read the final results.

| Experiment | `srm_p_value` while running | Defaults after complete | Final results |
|---|---|---|---|
| variant_decision | 0.933 | 100 / 0 | `srm_p_value: null`, `is_final: true` |
| control_decision | 0.812 | 0 / 0 | `srm_p_value: null`, `is_final: true` |

Seen in three separate runs: also in `f4` (0.914 while running, `null` final) and in `spike/verify_v2295_log.txt` (0.370 and 0.326 while running, both `null` final). The arm counts and chances to win are unchanged between the last running snapshot and the final one; only the SRM value is lost.

What it means for GAVEL: on final results, a missing SRM value is shown as "split not checked by Flagsmith", never as a pass. GAVEL's own decision is taken on the running results, where the restored weights give a real value.

## Finding 4: completing does not compute results, while the docs say results are frozen as final

Script: `spike/repro/f4_complete_does_not_compute.py`.

1. Refresh, read results (`is_final: false`).
2. `complete/` with a variant decision.
3. 5 s later and 60 s later, with no refresh requested: the same `as_of` as before completion, `is_final: false`.
4. A refresh straight after completion: HTTP 429, `{"detail":"A refresh was requested recently. Try again later. Expected available in 239 seconds."}`.
5. After the 5-minute limit, a refresh: `is_final: true`.
6. A refresh once final: HTTP 400, `{"detail":"Results are final for this completed experiment."}`.

Flagsmith's "Analyse an experiment" page says that after ending an experiment "Results are frozen as final and the flag is unlocked" ([docs](https://docs.flagsmith.com/experimentation/analyse-an-experiment)). Observed: they become final only at the next refresh the 5-minute limit allows, and only if something requests it.

What it means for GAVEL: after an approval, the console shows "completed, final results pending until HH:MM", and the watch loop requests that refresh itself. That refresh is a follow-up, not one of the approved calls.

## Finding 5: writing the weights back is accepted while running, and changes what non-cohort identities get

Script: `spike/repro/f5_weight_restore_outside_cohort.py`. One experiment with rollout 50%.

| Defaults | 300 identities served (control / blue / green) |
|---|---|
| 0 / 0, as Flagsmith left them | 201 / 59 / 40 |
| 33 / 33, written back | 110 / 100 / 90 |

Identities outside the 50% cohort get the environment default. With the defaults at 0 they get control; with the weights written back they get the variants too. GAVEL's seed writes the weights back (with `flagsmith flag update --weight`) only for experiments at 100% rollout, where nobody is outside the cohort.

## The refresh limit (documented, recorded here for completeness)

Results are computed only when `POST .../results/refresh/` (or `.../exposures/refresh/`) is called, at most once per experiment every 5 minutes. An early call returns 429 with the body quoted in finding 4. This is documented: "Results are computed on demand: click Refresh results (at most once every 5 minutes)" ([docs](https://docs.flagsmith.com/experimentation/analyse-an-experiment)). GAVEL's watch loop is what requests the refresh.

## One reset where Flagsmith's own bucketing failed its own SRM check

During one demo reset (seeded by `scripts/seed.py`, 600 identities, expected 50/50), `search_ranking` was bucketed 341 control / 259 semantic and Flagsmith returned `srm_p_value` 0.00082, below the policy's 0.001. GAVEL refused it, as designed. The next reset was balanced. Traffic and bucketing are Flagsmith's; GAVEL only read the value.

## What the results payload contains

```
results.payload.metrics[].variants[<key>]   = {n, sum, sum_squares}                      raw totals per arm
results.payload.metrics[].inference[<key>]  = {lift, ci_low, ci_high, chance_to_win} or null
results.payload.srm_p_value                 = float or null
exposures.payload.excluded_identities       = quarantine count
results.is_final, results.as_of, results.refresh_requested_at, results.last_error_at
```

- Before any refresh, `GET .../results/` returns `{"results": null}`. After a refresh is requested and before it computes, `payload` is null.
- Floors: Flagsmith shows "Collecting data" while a variation has "fewer than 50 identities (or fewer than 5 conversions, for occurrence metrics)" ([docs](https://docs.flagsmith.com/experimentation/analyse-an-experiment)). GAVEL reads the same floors from `variants[].n` and `variants[].sum`; a null `inference` only corroborates.
- There is no verdict field. Verdicts come from comparing Flagsmith's numbers against the compiled policy.

## Other observed facts

- Flagsmith's MCP server has tools for reading experiments (`list_experiments`, `get_experiment`, `get_experiment_results`, `get_experiment_exposures`) and none for start, complete or refresh. Flagsmith's coding-agent setup page says "Don't use the Flagsmith MCP server: it can't start experiments." ([docs](https://docs.flagsmith.com/experimentation/set-up-with-a-coding-agent)). GAVEL reads through MCP and writes through the Admin API, which is where the two meet.
- `get_experiment` through MCP returns `rollout_decision` and `rollout_variant` once completed, so GAVEL verifies a completion with a fresh MCP read (exercised by `tests/test_smoke.py` against the running stack).
- The Organisation API key cannot create environments on this instance (`POST /environments/` needs a user token), so the seed logs in as the admin user for that one call.
- A variant `key` passed inline in `multivariate_options` on feature create is ignored. Add variants with `POST .../mv-options/` or `flagsmith feature variant add --key`.

## Earlier observations on v2.291.0, kept for the record

The first spike ran on v2.291.0 (image commit `579a8c31`). Its scripts are `spike/01_bootstrap.py` to `spike/08_mcp_reads.py` and its request log is `spike/repro_log.txt`. Two of its observations no longer hold on v2.295.2: completing an experiment did not change what was served (the rollout override kept serving the old split, so GAVEL rolled the winner to 100% before completing), and `complete/` took no body. Both changed with the rollout decision added in v2.295.0 ([PR #9018](https://github.com/Flagsmith/flagsmith/pull/9018), [PR #9021](https://github.com/Flagsmith/flagsmith/pull/9021)).
