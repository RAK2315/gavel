"""Clean reproduction in a fresh project + environment.
X: default weights left as Flagsmith leaves them.      -> expect srm_p_value null
Y: default weights restored with PUT after start.       -> expect srm_p_value set; then complete and time is_final
Z: Correction 1 seed: control exposures dropped, blue much better -> want chance_to_win > 0.95 AND srm < 0.001
Every Admin API call is logged with method, path and status to repro_log.txt."""
import json
import random
import time
from collections import Counter

import requests
from flagsmith import Flagsmith
from flagsmith.analytics import EventProcessorConfig
from fs import BASE, load

s = load()
H = {"Authorization": f"Api-Key {s['org_api_key']}", "Content-Type": "application/json"}
LOG = open("repro_log.txt", "w")


def api(method, path, body=None, ok=(200, 201, 202), headers=None):
    r = requests.request(method, BASE + path, headers=headers or H, data=json.dumps(body) if body is not None else None)
    line = f"{time.strftime('%H:%M:%S')} {method} /api/v1{path} -> {r.status_code}"
    if body is not None:
        line += f"  body={json.dumps(body)}"
    print(line, file=LOG, flush=True)
    if r.status_code not in ok:
        raise SystemExit(f"{line}\n{r.text[:500]}")
    return r.json() if r.text else None


def note(msg):
    print(msg, flush=True)
    print(f"# {msg}", file=LOG, flush=True)


def defaults(E, f):
    fs_ = api("GET", f"/environments/{E}/featurestates/?feature={f}")["results"][0]
    return fs_, {m["multivariate_feature_option"]: m["percentage_allocation"] for m in fs_["multivariate_feature_state_values"]}


def put_defaults(E, f, env_id, weight):
    fs_, _ = defaults(E, f)
    api("PUT", f"/environments/{E}/featurestates/{fs_['id']}/", {
        "id": fs_["id"], "feature": f, "environment": env_id, "enabled": True, "feature_state_value": "control",
        "multivariate_feature_state_values": [dict(m, percentage_allocation=weight) for m in fs_["multivariate_feature_state_values"]]})


# --- fresh project + environment + warehouse
# Project create returns 403 on this free-plan org (one project), so use a fresh environment in project 1.
UH = {"Authorization": f"Token {s['token']}", "Content-Type": "application/json"}
P = s["project_id"]
env = api("POST", "/environments/", {"name": f"repro-{int(time.time())}", "project": P}, headers=UH)
E, ENV_ID = env["api_key"], env["id"]
SUF = str(int(time.time()))[-5:]  # features are project-wide, so names must be new
api("POST", f"/environments/{E}/warehouse-connections/", {"warehouse_type": "postgres", "name": "flagsmith-db",
                                                          "config": {"source": "flagsmith_database"}})
note(f"fresh environment {E} in project {P}")

exps = {}
for name in ("x", "y", "z"):
    f = api("POST", f"/projects/{P}/features/", {"name": f"repro_{name}_{SUF}", "type": "STANDARD", "initial_value": "control",
                                                 "default_enabled": True})["id"]
    mv = [api("POST", f"/projects/{P}/features/{f}/mv-options/", {"type": "unicode", "string_value": v, "key": v,
                                                                   "default_percentage_allocation": 0, "feature": f})["id"]
          for v in ("blue", "green")]
    put_defaults(E, f, ENV_ID, 33)
    note(f"[{name}] step 1, defaults set before experiment exists: {defaults(E, f)[1]}")
    m = api("POST", f"/environments/{E}/experiment-metrics/", {"name": f"purchase_{name}", "aggregation": "occurrence",
                                                                "direction": "up", "definition": {"version": 1, "event": f"purchase_{name}"}})["id"]
    x = api("POST", f"/environments/{E}/experiments/", {
        "feature": f, "name": f"repro {name}", "hypothesis": "repro",
        "metrics": [{"metric": m, "expected_direction": "increase"}],
        "experiment_rollout": {"enabled": True, "rollout_percentage": 100,
                               "feature_state_value": {"type": "string", "value": "control"},
                               "multivariate_feature_state_values": [{"multivariate_feature_option": mv[0], "percentage_allocation": 33},
                                                                     {"multivariate_feature_option": mv[1], "percentage_allocation": 33}]}})["id"]
    note(f"[{name}] step 2, after experiment create (status created): {defaults(E, f)[1]}")
    api("POST", f"/environments/{E}/experiments/{x}/start/")
    note(f"[{name}] step 3, after start: {defaults(E, f)[1]}")
    if name in ("y", "z"):
        put_defaults(E, f, ENV_ID, 33)
        note(f"[{name}] step 4, after PUT restore: {defaults(E, f)[1]}")
    exps[name] = {"feature": f"repro_{name}_{SUF}", "event": f"purchase_{name}", "id": x}

# --- traffic (stable identity keys)
fs = Flagsmith(environment_key=E, api_url="http://127.0.0.1:8000/api/v1/", enable_events=True,
               event_processor_config=EventProcessorConfig(events_api_url="http://127.0.0.1:8000/api/",
                                                           max_buffer_items=100, flush_interval_seconds=1))
PLAN = {"x": (300, {"control": .10, "blue": .20, "green": .10}, 0.0),
        "y": (300, {"control": .10, "blue": .20, "green": .10}, 0.0),
        "z": (600, {"control": .10, "blue": .22, "green": .11}, 0.35)}
for name, (n, rates, drop) in PLAN.items():
    rng = random.Random(7)
    seen = Counter()
    for i in range(n):
        ident = f"repro-{name}-{i:05d}"
        v = fs.get_identity_flags(ident).get_flag(exps[name]["feature"]).value
        if v == "control" and rng.random() < drop:
            continue  # simulated exposure-logging bug on the control arm
        fs.track_exposure_event(exps[name]["feature"], identifier=ident, value=v)
        seen[v] += 1
        if rng.random() < rates[v]:
            fs.track_event(exps[name]["event"], identifier=ident)
    note(f"[{name}] sent exposures {dict(seen)}")
time.sleep(5)

# --- refresh and read
for name in ("x", "y", "z"):
    root = f"/environments/{E}/experiments/{exps[name]['id']}"
    api("POST", f"{root}/results/refresh/")
    api("POST", f"{root}/exposures/refresh/")
time.sleep(3)
for name in ("x", "y", "z"):
    res = api("GET", f"/environments/{E}/experiments/{exps[name]['id']}/results/")["results"]["payload"]
    inf = res["metrics"][0]["inference"]
    note(f"[{name}] srm_p_value={res['srm_p_value']}  blue chance_to_win={inf['blue'] and round(inf['blue']['chance_to_win'], 4)}"
         f"  n={ {k: v['n'] for k, v in res['metrics'][0]['variants'].items()} }")

# --- complete y and time the automatic final computation
root = f"/environments/{E}/experiments/{exps['y']['id']}"
t0 = time.time()
api("POST", f"{root}/complete/")
while True:
    r = api("GET", f"{root}/results/")["results"]
    if r["is_final"]:
        break
    time.sleep(0.1)
note(f"[y] complete -> results is_final after {round(time.time() - t0, 2)}s; as_of={r['as_of']}")
e2 = api("GET", f"{root}/exposures/")["exposures"]
note(f"[y] exposures is_final={e2['is_final']}")
api("POST", f"{root}/complete/", ok=(400,))
note("[y] second complete -> 400 as expected")
