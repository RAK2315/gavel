"""The decision function. Pure: no I/O, no clock reads (`now` is passed in), and no arithmetic on statistics.
It only compares the numbers Flagsmith produced against the compiled policy's thresholds, in a strict order:
invalid, then insufficient data, then guardrails, then winning / losing / inconclusive, then duration."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from gavel.policy.schema import Policy, _duration

RESULTS = "flagsmith:get_experiment_results"
EXPOSURES = "flagsmith:get_experiment_exposures"
EXPERIMENT = "flagsmith:get_experiment"
PRIMARY_DIRECTIONS = ("increase", "decrease")
GUARDRAIL_DIRECTIONS = ("not_increase", "not_decrease")
# The checks in the order they run. Each decision carries one entry per check, so a reader can see what passed
# before the deciding check, and what was never looked at because an earlier one decided.
CHECKS = ("split", "quarantine", "floors", "guardrails", "primary", "duration")


@dataclass
class Snapshot:
    experiment: dict
    results: dict | None
    exposures: dict | None


def _decision(verdict, recommendation, rule, evidence, policy, trace, *, winner=None, reason=None, metric_id=None) -> dict:
    checks = [{"check": c, **trace.get(c, {"status": "not_reached", "detail": "Not checked: an earlier check decided."})}
              for c in CHECKS]
    return {"verdict": verdict, "recommendation": recommendation, "winner_key": winner,
            "fired_rule": policy.rule(rule), "evidence": evidence, "refusal_reason": reason,
            "primary_metric_id": metric_id, "checks": checks}


def _ev(field: str, value, source: str = RESULTS) -> dict:
    return {"field": field, "value": value, "source": source}


def arms_of(experiment: dict) -> tuple[str, list[str]]:
    treatments = [o["key"] for o in experiment["feature"]["multivariate_options"]]
    return "control", treatments


def evaluate(snapshot: Snapshot, policy: Policy, now: datetime) -> dict:
    exp = snapshot.experiment
    control, treatments = arms_of(exp)
    trace: dict[str, dict] = {}

    def mark(check: str, status: str, detail: str) -> None:
        trace[check] = {"status": status, "detail": detail}

    payload = (snapshot.results or {}).get("payload")
    if payload is None:
        mark("floors", "decided", "Flagsmith has not computed results yet.")
        return _decision("insufficient_data", "wait", "floors", [], policy, trace,
                         reason="Flagsmith has not computed results yet. GAVEL requests a refresh when allowed.")

    metric_meta = {m["metric"]: m for m in exp.get("metrics", [])}
    results_by_metric = {m["metric_id"]: m for m in payload.get("metrics", [])}
    primary_id = next((m["metric"] for m in exp.get("metrics", []) if m["expected_direction"] in PRIMARY_DIRECTIONS),
                      next(iter(results_by_metric), None))
    guardrail_ids = [m["metric"] for m in exp.get("metrics", []) if m["expected_direction"] in GUARDRAIL_DIRECTIONS]
    primary = results_by_metric.get(primary_id, {"variants": {}, "inference": {}})
    inference = primary.get("inference") or {}

    srm = payload.get("srm_p_value")
    excluded = ((snapshot.exposures or {}).get("payload") or {}).get("excluded_identities")
    evidence = [_ev("srm_p_value", srm), _ev("excluded_identities", excluded, EXPOSURES)]
    for arm in [control, *treatments]:
        stats = primary.get("variants", {}).get(arm)
        evidence.append(_ev(f"n.{arm}", stats and stats["n"]))
        evidence.append(_ev(f"conversions.{arm}", stats and stats["sum"]))
    for t in treatments:
        inf = inference.get(t)
        evidence.append(_ev(f"chance_to_win.{t}", inf and inf["chance_to_win"]))
        evidence.append(_ev(f"lift.{t}", inf and [inf["lift"], inf["ci_low"], inf["ci_high"]]))

    def done(verdict, recommendation, rule, decided=None, detail="", **kw):
        if decided:
            mark(decided, "decided", detail or kw.get("reason") or "")
        return _decision(verdict, recommendation, rule, evidence, policy, trace, metric_id=primary_id, **kw)

    # 1. A broken split poisons every other number, even a 98% chance to win, so it is checked first.
    if srm is not None and srm < policy.srm_alpha:
        return done("invalid", "investigate", "srm", "split",
                    reason=f"Flagsmith's SRM check gives p = {srm:.2g}, below {policy.srm_alpha}. The traffic split is "
                           "not what was configured, so the result cannot be trusted.")
    if srm is None:
        mark("split", "unknown", "Flagsmith returned no SRM value yet. Checked again once the floors are met.")
    else:
        mark("split", "ok", f"SRM p = {srm:.2g}, at or above {policy.srm_alpha}: users are split as configured.")
    if excluded is not None and excluded > policy.max_excluded_identities:
        return done("invalid", "investigate", "quarantine", "quarantine",
                    reason=f"{excluded} identities were quarantined for seeing more than one variant "
                           f"(limit {policy.max_excluded_identities}).")
    mark("quarantine", "ok" if excluded is not None else "unknown",
         f"{excluded} quarantined, limit {policy.max_excluded_identities}." if excluded is not None
         else "Flagsmith has not reported quarantined identities yet.")

    # 2. Documented floors, read from raw counts. A null inference only corroborates.
    for metric_id in [primary_id, *guardrail_ids]:
        m = results_by_metric.get(metric_id)
        name = metric_meta.get(metric_id, {}).get("metric_name", f"metric {metric_id}")
        occurrence = metric_meta.get(metric_id, {}).get("aggregation", "occurrence") == "occurrence"
        if m is None:
            return done("insufficient_data", "wait", "floors", "floors", reason=f"Flagsmith has no results for {name} yet.")
        for arm in [control, *treatments]:
            stats = m["variants"].get(arm)
            if stats is None or stats["n"] < policy.min_identities_per_arm:
                n = stats["n"] if stats else 0
                return done("insufficient_data", "wait", "floors", "floors",
                            reason=f"{arm} has n = {n} identities on {name}; the floor is "
                                   f"{policy.min_identities_per_arm} per arm.")
            if occurrence and stats["sum"] < policy.min_conversions_per_arm:
                return done("insufficient_data", "wait", "floors", "floors",
                            reason=f"{arm} has {stats['sum']:g} conversions on {name}; the floor is "
                                   f"{policy.min_conversions_per_arm} per arm.")
        missing = [t for t in treatments if not (m.get("inference") or {}).get(t)]
        if missing:
            return done("insufficient_data", "wait", "floors", "floors",
                        reason=f"Floors are met but Flagsmith returned no inference for {', '.join(missing)} on {name}.")

    mark("floors", "ok", f"Every arm has at least {policy.min_identities_per_arm} identities and "
                         f"{policy.min_conversions_per_arm} conversions.")
    if srm is None:
        # A missing SRM value is never a pass. Two observed causes (docs/SPIKE.md, findings 1 and 3).
        cause = ("Final results after completion always lack it: the rollout decision rewrote the flag's default "
                 "weights, which Flagsmith's check reads.") if exp.get("status") == "completed" else (
                 "This happens when the flag's default variant weights are 0, which creating an experiment sets.")
        return done("invalid", "investigate", "srm_unavailable", "split",
                    reason=f"Every arm has enough data but Flagsmith returned no SRM value, so the split was not checked. "
                           f"{cause}")

    # 3. Guardrails before the primary metric.
    for metric_id in guardrail_ids:
        for t in treatments:
            chance = results_by_metric[metric_id]["inference"][t]["chance_to_win"]
            evidence.append(_ev(f"guardrail.{metric_meta[metric_id]['metric_name']}.chance_to_win.{t}", chance))
            if chance <= policy.guardrail_max_chance_to_win:
                return done("losing", "rollback", "guardrail", "guardrails", winner=control,
                            detail=f"{t} has {chance:.1%} chance to beat control on guardrail "
                                   f"{metric_meta[metric_id]['metric_name']}, "
                                   f"at or below {policy.guardrail_max_chance_to_win:.0%}.")
    mark("guardrails", "ok" if guardrail_ids else "skipped",
         "No guardrail metric is getting worse." if guardrail_ids else "This experiment has no guardrail metrics.")

    # 4. The primary metric.
    best = max(treatments, key=lambda t: inference[t]["chance_to_win"])
    best_chance = inference[best]["chance_to_win"]
    if best_chance >= policy.ship_threshold:
        return done("winning", "ship", "ship", "primary", winner=best,
                    detail=f"{best} has {best_chance:.1%} chance to beat control, at or above {policy.ship_threshold:.0%}.")
    if all(inference[t]["chance_to_win"] <= policy.rollback_threshold for t in treatments):
        return done("losing", "rollback", "rollback", "primary", winner=control,
                    detail=f"Every variant is at or below {policy.rollback_threshold:.0%} chance to beat control.")
    mark("primary", "ok", f"Best is {best} at {best_chance:.1%}: between {policy.rollback_threshold:.0%} and "
                          f"{policy.ship_threshold:.0%}, so no winner and no loser yet.")

    # 5. Duration, only for an inconclusive experiment.
    started = exp.get("started_at")
    limit = f"the policy's limit is {_duration(policy.max_duration_hours)}"
    if started and now >= datetime.fromisoformat(started.replace("Z", "+00:00")) + timedelta(hours=policy.max_duration_hours):
        evidence.append(_ev("started_at", started, EXPERIMENT))
        return done("inconclusive", "stop_inconclusive", "max_duration", "duration", winner=control,
                    detail=f"Running longer than allowed; {limit}.")
    mark("duration", "ok", f"Still inside the time limit; {limit}.")
    return done("inconclusive", "wait", "inconclusive")
