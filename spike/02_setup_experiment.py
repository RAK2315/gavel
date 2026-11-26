"""Warehouse -> multivariate flag -> metric -> experiment -> start. Uses Organisation API key only."""
import json
import sys

from fs import call, load, save

s = load()
A = f"Api-Key {s['org_api_key']}"
E, P = s["env_key"], s["project_id"]
SUFFIX = sys.argv[1] if len(sys.argv) > 1 else "a"

# 1. Warehouse: Flagsmith's own Postgres
wh = call("GET", f"/environments/{E}/warehouse-connections/", auth=A)
if not wh:
    wh = [call("POST", f"/environments/{E}/warehouse-connections/", auth=A, body={"warehouse_type": "postgres", "name": "flagsmith-db",
                                                                             "config": {"source": "flagsmith_database"}})]
print("warehouse:", json.dumps(wh[0])[:300])

# 2. Multivariate flag with two keyed variations
flag_name = f"checkout_button_{SUFFIX}"
feat = call("POST", f"/projects/{P}/features/", auth=A, body={
    "name": flag_name, "type": "STANDARD", "initial_value": "control", "default_enabled": True})
mv = []
for v in ("blue", "green"):
    mv.append(call("POST", f"/projects/{P}/features/{feat['id']}/mv-options/", auth=A, body={
        "type": "unicode", "string_value": v, "key": v, "default_percentage_allocation": 0, "feature": feat["id"]}))
print("feature:", feat["id"], [(o["id"], o.get("key"), o.get("string_value")) for o in mv])
if any(o.get("key") is None for o in mv):
    sys.exit("variant key not persisted; stop before starting experiment")

# 3. Metric
metric = call("POST", f"/environments/{E}/experiment-metrics/", auth=A, body={
    "name": f"purchase_{SUFFIX}", "aggregation": "occurrence", "direction": "up",
    "definition": {"version": 1, "event": f"purchase_{SUFFIX}"}})
print("metric:", metric["id"])

# 4. Experiment (control 34 / blue 33 / green 33)
exp = call("POST", f"/environments/{E}/experiments/", auth=A, body={
    "feature": feat["id"], "name": f"Checkout button {SUFFIX}", "hypothesis": "A coloured button raises purchases.",
    "metrics": [{"metric": metric["id"], "expected_direction": "increase"}],
    "experiment_rollout": {"enabled": True, "rollout_percentage": 100,
                           "feature_state_value": {"type": "string", "value": "control"},
                           "multivariate_feature_state_values": [
                               {"multivariate_feature_option": mv[0]["id"], "percentage_allocation": 33},
                               {"multivariate_feature_option": mv[1]["id"], "percentage_allocation": 33}]}})
print("experiment:", exp["id"], exp.get("status"))

# 5. Start
started = call("POST", f"/environments/{E}/experiments/{exp['id']}/start/", auth=A)
print("after start:", json.dumps(started)[:600])

s.setdefault("experiments", {})[SUFFIX] = {"feature_id": feat["id"], "flag": flag_name, "metric_id": metric["id"],
                                           "metric_event": f"purchase_{SUFFIX}", "experiment_id": exp["id"],
                                           "mv": {o["key"]: o["id"] for o in mv}}
save(s)
