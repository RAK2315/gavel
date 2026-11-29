"""Seed GAVEL's Flagsmith Cloud check: two experiments in an existing Cloud project, plus GAVEL's off switch.

Needs in .env: FLAGSMITH_CLOUD_ORG_API_KEY and a Cloud project named gavel-cloud-check (create it in the dashboard:
Cloud gives it Development and Production environments). Development holds the experiments; Production holds the
off-switch flag gavel_actions_enabled. Uses only the Admin API (no CLI container, no admin password).

- checkout_cta: default weights written back after start, so Flagsmith's SRM check runs.
- signup_form: set up the usual way, weights left at 0, so the SRM check returns no value and GAVEL refuses.

Writes .env.cloud: the settings gavel-api needs to run against Cloud (see docs/VERIFICATION.md, Flagsmith Cloud).
Run once; re-running reuses what exists and sends no traffic twice for the same identities.
"""

import sys
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim import simulator  # noqa: E402
from sim.scenarios import SCENARIOS  # noqa: E402

API = "https://api.flagsmith.com"
PROJECT_NAME = "gavel-cloud-check"
FLAGS = {"checkout_cta": True, "signup_form": False}  # flag -> write the default weights back after start
SWITCH = "gavel_actions_enabled"


class Cloud:
    def __init__(self, key: str):
        self.c = httpx.Client(base_url=f"{API}/api/v1", headers={"Authorization": f"Api-Key {key}"}, timeout=30)

    def call(self, method: str, path: str, body=None, ok=(200, 201, 202, 204)):
        r = self.c.request(method, path, json=body)
        print(f"  {method} {path} -> {r.status_code}")
        if r.status_code not in ok:
            sys.exit(f"Flagsmith Cloud refused {method} {path}: {r.status_code} {r.text[:400]}")
        return r.json() if r.content else None

    def publish(self, env_id: int, feature_id: int, state: dict) -> None:
        """Cloud environments use v2 feature versioning: environment defaults change by publishing a new version."""
        self.call("POST", f"/environments/{env_id}/features/{feature_id}/versions/",
                  {"publish_immediately": True, "feature_states_to_update": [{"feature_segment": None, **state}]})


def main() -> None:
    env = dotenv_values(ROOT / ".env")
    key = (env.get("FLAGSMITH_CLOUD_ORG_API_KEY") or "").strip()
    if not key:
        sys.exit("No FLAGSMITH_CLOUD_ORG_API_KEY in .env.")
    fs = Cloud(key)
    project = next((p for p in fs.call("GET", "/projects/") if p["name"] == PROJECT_NAME), None)
    if project is None:
        sys.exit(f"Create a project named {PROJECT_NAME} in the Flagsmith Cloud dashboard first.")
    pid = project["id"]
    envs = {e["name"]: e for e in fs.call("GET", f"/environments/?project={pid}")["results"]}
    demo, control = envs["Development"]["api_key"], envs["Production"]["api_key"]
    demo_id, control_id = envs["Development"]["id"], envs["Production"]["id"]

    print("1. Flags with keyed variants (weights 0), and the off switch")
    features = {f["name"]: f for f in fs.call("GET", f"/projects/{pid}/features/?page_size=100")["results"]}
    for flag in [*FLAGS, SWITCH]:
        if flag not in features:
            features[flag] = fs.call("POST", f"/projects/{pid}/features/", {
                "name": flag, "type": "STANDARD", "initial_value": "control" if flag != SWITCH else None,
                "default_enabled": flag != SWITCH})
    for flag in FLAGS:
        f = features[flag]
        have = {o["key"] for o in fs.call("GET", f"/projects/{pid}/features/{f['id']}/")["multivariate_options"]}
        for v in SCENARIOS[flag]["variants"]:
            if v not in have:
                fs.call("POST", f"/projects/{pid}/features/{f['id']}/mv-options/", {
                    "type": "unicode", "string_value": v, "key": v, "default_percentage_allocation": 0, "feature": f["id"]})
    switch_fs = fs.call("GET", f"/environments/{control}/featurestates/?feature={features[SWITCH]['id']}")["results"][0]
    if not switch_fs["enabled"]:
        fs.publish(control_id, features[SWITCH]["id"], {"enabled": True,
                                                         "feature_state_value": {"type": "unicode", "string_value": ""}})

    print("2. Metrics and experiments, started")
    existing = {x["feature"]["name"] if isinstance(x["feature"], dict) else x["feature"]: x
                for x in fs.call("GET", f"/environments/{demo}/experiments/")["results"]}
    for flag, restore in FLAGS.items():
        f = fs.call("GET", f"/projects/{pid}/features/{features[flag]['id']}/")
        options = {o["key"]: o["id"] for o in f["multivariate_options"]}
        share = 100 // (len(options) + 1)
        if flag not in existing and f["id"] not in existing:
            sc = SCENARIOS[flag]
            metric = fs.call("POST", f"/environments/{demo}/experiment-metrics/", {
                "name": sc["event"], "aggregation": "occurrence", "direction": "up",
                "definition": {"version": 1, "event": sc["event"]}})
            exp = fs.call("POST", f"/environments/{demo}/experiments/", {
                "feature": f["id"], "name": sc["title"], "hypothesis": sc["hypothesis"],
                "metrics": [{"metric": metric["id"], "expected_direction": "increase"}],
                "experiment_rollout": {"enabled": True, "rollout_percentage": 100,
                                       "feature_state_value": {"type": "string", "value": "control"},
                                       "multivariate_feature_state_values": [
                                           {"multivariate_feature_option": o, "percentage_allocation": share}
                                           for o in options.values()]}})
            fs.call("POST", f"/environments/{demo}/experiments/{exp['id']}/start/")
        state = fs.call("GET", f"/environments/{demo}/featurestates/?feature={f['id']}")["results"][0]
        weights = {m["multivariate_feature_option"]: m["percentage_allocation"]
                   for m in state["multivariate_feature_state_values"]}
        print(f"  {flag}: default weights after start {sorted(weights.values())}")
        if restore and not any(weights.values()):
            fs.publish(demo_id, f["id"], {
                "enabled": True, "feature_state_value": {"type": "unicode", "string_value": "control"},
                "multivariate_feature_state_values": [{"multivariate_feature_option": o, "percentage_allocation": share}
                                                      for o in options.values()]})

    print("3. Simulated traffic through the Flagsmith Python SDK, to Cloud")
    data = ROOT / "data"
    for flag in FLAGS:
        sent = simulator.load_state(data, demo).get(flag, {}).get("next_index", 0)
        if sent == 0:
            r = simulator.send(API, demo, flag, SCENARIOS[flag]["seed_identities"], data)
            print(f"  {flag}: exposures {r['exposures']} conversions {r['conversions']}")
        else:
            print(f"  {flag}: {sent} identities already sent")

    (ROOT / ".env.cloud").write_text("\n".join([
        "# Written by scripts/seed_cloud.py. Export these over .env to run gavel-api against Flagsmith Cloud.",
        f"FLAGSMITH_API_URL={API}",
        "FLAGSMITH_MCP_URL=http://127.0.0.1:8003/mcp",
        f"FLAGSMITH_ORG_API_KEY={key}",
        f"FLAGSMITH_PROJECT_ID={pid}",
        f"FLAGSMITH_ENV_KEY={demo}",
        f"FLAGSMITH_CONTROL_ENV_KEY={control}",
        "GAVEL_DB_PATH=data/gavel-cloud.db",
        "GAVEL_TICK_SECONDS=10",
        ""]), encoding="utf-8", newline="\n")
    print(f"Seeded Flagsmith Cloud project {pid} at {time.strftime('%H:%M:%S')}. Settings in .env.cloud.")


if __name__ == "__main__":
    main()
