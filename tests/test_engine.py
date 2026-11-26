"""The policy engine: five verdicts with strict precedence, and correct refusals. Fixtures are real Flagsmith reads,
plus edited copies for states the live seed does not produce on its own."""

import copy
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from gavel.policy.engine import Snapshot, evaluate
from gavel.policy.schema import load_compiled
from gavel.policy.setup_check import check_setup

FIX = Path(__file__).parent / "fixtures"
POLICY = load_compiled()
NOW = datetime(2026, 11, 18, 14, 0, tzinfo=UTC)


def snap(name: str) -> Snapshot:
    d = json.loads((FIX / f"{name}.json").read_text())
    return Snapshot(experiment=d["experiment"], results=d["results"], exposures=d["exposures"])


def metric(s: Snapshot, i: int = 0) -> dict:
    return s.results["payload"]["metrics"][i]


def test_real_checkout_below_threshold_is_inconclusive_and_waits():
    d = evaluate(snap("checkout_cta"), POLICY, NOW)
    assert (d["verdict"], d["recommendation"]) == ("inconclusive", "wait")


def test_winning_ships_the_best_variant():
    s = snap("checkout_cta")
    metric(s)["inference"]["bold"]["chance_to_win"] = 0.962
    d = evaluate(s, POLICY, NOW)
    assert (d["verdict"], d["recommendation"], d["winner_key"]) == ("winning", "ship", "bold")
    assert d["fired_rule"]["id"] == "ship"
    assert d["fired_rule"]["text"].startswith("Ship a winner")


def test_threshold_is_inclusive():
    s = snap("checkout_cta")
    metric(s)["inference"]["bold"]["chance_to_win"] = 0.95
    assert evaluate(s, POLICY, NOW)["verdict"] == "winning"


def test_losing_when_every_variant_is_below_rollback_threshold():
    s = snap("checkout_cta")
    for v in metric(s)["inference"].values():
        v["chance_to_win"] = 0.03
    d = evaluate(s, POLICY, NOW)
    assert (d["verdict"], d["recommendation"], d["winner_key"]) == ("losing", "rollback", "control")


def test_one_bad_variant_alone_is_not_losing():
    s = snap("checkout_cta")
    metric(s)["inference"]["subtle"]["chance_to_win"] = 0.02
    assert evaluate(s, POLICY, NOW)["verdict"] == "inconclusive"


def test_real_search_ranking_is_inconclusive():
    assert evaluate(snap("search_ranking"), POLICY, NOW)["verdict"] == "inconclusive"


def test_real_onboarding_is_insufficient_data_from_the_floors():
    d = evaluate(snap("onboarding_tooltip"), POLICY, NOW)
    assert (d["verdict"], d["recommendation"]) == ("insufficient_data", "wait")
    assert "n = 16" in d["refusal_reason"] or "16" in d["refusal_reason"]


def test_real_pricing_banner_srm_is_invalid():
    d = evaluate(snap("pricing_banner"), POLICY, NOW)
    assert (d["verdict"], d["recommendation"]) == ("invalid", "investigate")
    assert d["fired_rule"]["id"] == "srm"


def test_srm_vetoes_a_985_chance_to_win_and_shows_both_facts():
    s = snap("pricing_banner")
    metric(s)["inference"]["annual_first"]["chance_to_win"] = 0.985
    s.results["payload"]["srm_p_value"] = 0.0000549
    d = evaluate(s, POLICY, NOW)
    assert d["verdict"] == "invalid"
    fields = {e["field"]: e["value"] for e in d["evidence"]}
    assert fields["srm_p_value"] == 0.0000549
    assert fields["chance_to_win.annual_first"] == 0.985


def test_floors_met_but_inference_null_is_insufficient_data():
    s = snap("search_ranking")
    metric(s)["inference"]["semantic"] = None
    d = evaluate(s, POLICY, NOW)
    assert d["verdict"] == "insufficient_data"
    assert "no inference" in d["refusal_reason"]


def test_floors_unmet_but_inference_present_is_still_insufficient_data():
    s = snap("onboarding_tooltip")
    metric(s)["inference"]["video"] = {"lift": 0.5, "ci_low": 0.1, "ci_high": 0.9, "chance_to_win": 0.99}
    assert evaluate(s, POLICY, NOW)["verdict"] == "insufficient_data"


def test_conversions_below_five_is_insufficient_data():
    s = snap("search_ranking")
    metric(s)["variants"]["control"]["sum"] = 4.0
    d = evaluate(s, POLICY, NOW)
    assert d["verdict"] == "insufficient_data"
    assert "conversions" in d["refusal_reason"]


def test_missing_arm_is_insufficient_data():
    s = snap("search_ranking")
    del metric(s)["variants"]["semantic"]
    assert evaluate(s, POLICY, NOW)["verdict"] == "insufficient_data"


def test_srm_null_below_floors_is_not_invalid():
    s = snap("onboarding_tooltip")
    assert s.results["payload"]["srm_p_value"] is None
    assert evaluate(s, POLICY, NOW)["verdict"] != "invalid"


def test_srm_null_with_floors_met_is_invalid_because_the_split_cannot_be_checked():
    s = snap("search_ranking")
    s.results["payload"]["srm_p_value"] = None
    d = evaluate(s, POLICY, NOW)
    assert (d["verdict"], d["fired_rule"]["id"]) == ("invalid", "srm_unavailable")


def test_final_results_without_srm_are_never_a_pass():
    # Observed on 2.295.2: completing rewrites the default weights, so final results carry srm_p_value null.
    s = snap("checkout_cta")
    s.experiment["status"] = "completed"
    s.results["is_final"] = True
    s.results["payload"]["srm_p_value"] = None
    metric(s)["inference"]["bold"]["chance_to_win"] = 0.97
    d = evaluate(s, POLICY, NOW)
    assert (d["verdict"], d["recommendation"], d["fired_rule"]["id"]) == ("invalid", "investigate", "srm_unavailable")
    assert "rollout decision rewrote" in d["refusal_reason"]
    split = next(c for c in d["checks"] if c["check"] == "split")
    assert split["status"] == "decided"


def test_quarantine_growth_is_invalid():
    s = snap("checkout_cta")
    s.exposures["payload"]["excluded_identities"] = 26
    d = evaluate(s, POLICY, NOW)
    assert (d["verdict"], d["fired_rule"]["id"]) == ("invalid", "quarantine")


def test_srm_comes_before_floors():
    s = snap("pricing_banner")
    metric(s)["variants"]["control"]["n"] = 10
    assert evaluate(s, POLICY, NOW)["verdict"] == "invalid"


def _with_guardrail(s: Snapshot, chance: float) -> Snapshot:
    s.experiment["metrics"].append({"metric": 99, "metric_name": "refund_requested", "aggregation": "occurrence",
                                    "direction": "down", "expected_direction": "not_increase"})
    guard = copy.deepcopy(metric(s))
    guard["metric_id"] = 99
    for v in guard["inference"].values():
        v["chance_to_win"] = 0.6
    guard["inference"]["bold"]["chance_to_win"] = chance
    s.results["payload"]["metrics"].append(guard)
    return s


def test_guardrail_regression_rolls_back_even_when_primary_is_winning():
    s = _with_guardrail(snap("checkout_cta"), chance=0.04)
    metric(s)["inference"]["bold"]["chance_to_win"] = 0.97
    d = evaluate(s, POLICY, NOW)
    assert (d["verdict"], d["recommendation"], d["fired_rule"]["id"]) == ("losing", "rollback", "guardrail")


def test_healthy_guardrail_does_not_block_shipping():
    s = _with_guardrail(snap("checkout_cta"), chance=0.5)
    metric(s)["inference"]["bold"]["chance_to_win"] = 0.97
    assert evaluate(s, POLICY, NOW)["recommendation"] == "ship"


def test_inconclusive_past_max_duration_stops():
    s = snap("search_ranking")
    later = datetime.fromisoformat(s.experiment["started_at"].replace("Z", "+00:00")) + timedelta(hours=337)
    d = evaluate(s, POLICY, later)
    assert (d["verdict"], d["recommendation"], d["winner_key"]) == ("inconclusive", "stop_inconclusive", "control")


def test_editing_max_duration_flips_the_recommendation():
    s = snap("search_ranking")
    short = POLICY.model_copy(update={"max_duration_hours": 0.1})
    an_hour_in = datetime.fromisoformat(s.experiment["started_at"].replace("Z", "+00:00")) + timedelta(hours=1)
    assert evaluate(s, POLICY, an_hour_in)["recommendation"] == "wait"
    assert evaluate(s, short, an_hour_in)["recommendation"] == "stop_inconclusive"


@pytest.mark.parametrize("results", [None, {"payload": None, "is_final": False, "as_of": None}])
def test_no_computed_results_yet_is_insufficient_data(results):
    s = snap("checkout_cta")
    s.results = results
    d = evaluate(s, POLICY, NOW)
    assert d["verdict"] == "insufficient_data"
    assert "not computed" in d["refusal_reason"]


def test_every_number_in_evidence_is_labelled_with_its_flagsmith_source():
    d = evaluate(snap("pricing_banner"), POLICY, NOW)
    assert d["evidence"]
    assert all(e["source"].startswith("flagsmith:") for e in d["evidence"])


def test_evaluate_is_deterministic_and_does_not_mutate_input():
    s = snap("checkout_cta")
    before = copy.deepcopy(s)
    assert evaluate(s, POLICY, NOW) == evaluate(s, POLICY, NOW)
    assert s == before


def trace(d: dict) -> dict:
    return {c["check"]: c["status"] for c in d["checks"]}


def test_checks_list_every_step_in_precedence_order():
    d = evaluate(snap("checkout_cta"), POLICY, NOW)
    assert [c["check"] for c in d["checks"]] == ["split", "quarantine", "floors", "guardrails", "primary", "duration"]
    assert all(c["detail"] for c in d["checks"])


def test_checks_show_the_ship_decision_after_every_earlier_check_passed():
    s = snap("checkout_cta")
    metric(s)["inference"]["bold"]["chance_to_win"] = 0.962
    t = trace(evaluate(s, POLICY, NOW))
    assert t["split"] == t["quarantine"] == t["floors"] == "ok"
    assert t["primary"] == "decided"
    assert t["duration"] == "not_reached"


def test_checks_show_srm_deciding_and_nothing_after_it():
    t = trace(evaluate(snap("pricing_banner"), POLICY, NOW))
    assert t["split"] == "decided"
    assert {t[c] for c in ("quarantine", "floors", "guardrails", "primary", "duration")} == {"not_reached"}


def test_checks_show_floors_deciding_for_thin_data():
    t = trace(evaluate(snap("onboarding_tooltip"), POLICY, NOW))
    assert t["floors"] == "decided"
    assert t["primary"] == "not_reached"


def test_checks_for_inconclusive_reach_duration():
    t = trace(evaluate(snap("search_ranking"), POLICY, NOW))
    assert t["primary"] == "ok"
    assert t["duration"] == "ok"


def _running(rollout_pct: float = 100.0) -> dict:
    exp = copy.deepcopy(snap("checkout_cta").experiment)
    exp["experiment_rollout"]["rollout_percentage"] = rollout_pct
    return exp


def test_setup_check_spots_zeroed_defaults_and_gives_the_exact_fix():
    items = check_setup(_running(), {"bold": 0.0, "subtle": 0.0}, "4", "ENV")
    assert [i["check"] for i in items] == ["zeroed_defaults"]
    assert items[0]["fix"] == ("flagsmith flag update checkout_cta --project 4 --environment ENV "
                               "--weight bold=33 --weight subtle=33 --yes")
    assert items[0]["finding"] == "1" and items[0]["fix_run_by_gavel"] is False


def test_setup_check_offers_no_fix_when_the_rollout_is_partial():
    items = check_setup(_running(50.0), {"bold": 0.0, "subtle": 0.0}, "4", "ENV")
    assert [(i["check"], i["fix"]) for i in items] == [("zeroed_defaults_partial", None)]


def test_setup_check_is_quiet_when_defaults_match_or_cannot_be_read():
    assert check_setup(_running(), {"bold": 33.0, "subtle": 33.0}, "4", "ENV") == []
    assert check_setup(_running(), None, "4", "ENV") == []


def test_setup_check_warns_that_final_results_lose_the_split_check():
    exp = {**_running(), "status": "completed", "experiment_rollout": None}
    assert [i["check"] for i in check_setup(exp, None, "4", "ENV")] == ["final_srm"]


def test_setup_check_flags_a_missing_primary_metric():
    exp = _running()
    exp["metrics"] = [{**exp["metrics"][0], "expected_direction": "not_increase"}]
    assert "no_primary_metric" in [i["check"] for i in check_setup(exp, {"bold": 33.0, "subtle": 33.0}, "4", "ENV")]
