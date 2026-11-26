"""Reproduce the platform behaviours GAVEL depends on, against a running self-hosted Flagsmith (tested on v2.295.2).

Run from the repo root with the stack up and .env filled by `make setup`:
    uv run python spike/verify_v2295.py
Every Admin API call and every observation is written to spike/verify_v2295_log.txt. It takes about 6 minutes,
because the second results refresh has to wait out Flagsmith's 5-minute refresh limit.

Experiments, all in one fresh environment, each with control plus two variants (blue, green):
  X  default weights left as Flagsmith leaves them                   -> finding 1 (SRM while running)
  Y  default weights restored with PUT, then completed with "variant" -> findings 2, 3, 4
  Z  default weights restored with PUT, then completed with "control" -> finding 3 (control decision)
  W  rollout 50%, weights restored with PUT                           -> finding 5 (identities outside the cohort)
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
from flagsmith import Flagsmith
from flagsmith.analytics import EventProcessorConfig

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from common import read_env  # noqa: E402

env = read_env()
API = env["FLAGSMITH_API_URL"].rstrip("/")
LOG = open(ROOT / "spike" / "verify_v2295_log.txt", "w", encoding="utf-8")
ORG = httpx.Client(base_url=API + "/api/v1", timeout=30, headers={"Authorization": f"Api-Key {env['FLAGSMITH_ORG_API_KEY']}"})


def log(msg: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    print(line, file=LOG, flush=True)


def call(method, path, body=None, ok=(200, 201, 202, 204), client=ORG, show_body=False):
    r = client.request(method, path, json=body)
    line = f"{method} /api/v1{path} -> {r.status_code}"
    if body is not None:
        line += f"  body={json.dumps(body)}"
    if show_body or r.status_code not in ok:
        line += f"\n    response={r.text[:600]}"
    log(line)
    if r.status_code not in ok:
        raise SystemExit("unexpected status, stopping")
    return r.json() if r.content else None


def defaults(E, feature_id):
    fs = call("GET", f"/environments/{E}/featurestates/?feature={feature_id}")["results"][0]
    return fs, {m["multivariate_feature_option"]: m["percentage_allocation"] for m in fs["multivariate_feature_state_values"]}


def put_defaults(E, feature_id, env_id, weights: dict[int, int]):
    fs, _ = defaults(E, feature_id)
    call("PUT", f"/environments/{E}/featurestates/{fs['id']}/", {
        "id": fs["id"], "feature": feature_id, "environment": env_id, "enabled": fs["enabled"],
        "feature_state_value": fs["feature_state_value"],
        "multivariate_feature_state_values": [dict(m, percentage_allocation=weights[m["multivariate_feature_option"]])
                                              for m in fs["multivariate_feature_state_values"]]})


def results(E, x):
    return call("GET", f"/environments/{E}/experiments/{x}/results/")["results"]


def wait_computed(E, x, after_as_of=None, seconds=60):
    deadline = time.time() + seconds
    while time.time() < deadline:
        r = results(E, x)
        if r and r.get("payload") and r.get("as_of") != after_as_of:
            return r
        time.sleep(2)
    return results(E, x)


def summary(r):
    if not r or not r.get("payload"):
        return f"no payload: {json.dumps(r)[:300]}"
    p = r["payload"]
    m = p["metrics"][0]
    n = {k: v["n"] for k, v in m["variants"].items()}
    ctw = {k: (round(v["chance_to_win"], 4) if v else None) for k, v in (m.get("inference") or {}).items()}
    return f"srm_p_value={p.get('srm_p_value')} is_final={r.get('is_final')} as_of={r.get('as_of')} n={n} chance_to_win={ctw}"


# Fresh environment. Creating environments needs a user token on this instance.
token = httpx.post(f"{API}/api/v1/auth/login/", json={"email": env["FLAGSMITH_ADMIN_EMAIL"],
                                                     "password": env["FLAGSMITH_ADMIN_PASSWORD"]}).json()["key"]
USER = httpx.Client(base_url=API + "/api/v1", timeout=30, headers={"Authorization": f"Token {token}"})
P = int(env["FLAGSMITH_PROJECT_ID"])
version = httpx.get(f"{API}/api/v1/", timeout=5)
newenv = call("POST", "/environments/", {"name": f"verify-{int(time.time())}", "project": P}, client=USER)
E, ENV_ID = newenv["api_key"], newenv["id"]
SUF = str(int(time.time()))[-5:]
call("POST", f"/environments/{E}/warehouse-connections/",
     {"warehouse_type": "postgres", "name": "flagsmith-db", "config": {"source": "flagsmith_database"}})
log(f"fresh environment {E} (id {ENV_ID}) in project {P}")

exps = {}
for name, rollout in (("x", 100), ("y", 100), ("z", 100), ("w", 50)):
    f = call("POST", f"/projects/{P}/features/", {"name": f"verify_{name}_{SUF}", "type": "STANDARD",
                                                  "initial_value": "control", "default_enabled": True})["id"]
    mv = {v: call("POST", f"/projects/{P}/features/{f}/mv-options/", {"type": "unicode", "string_value": v, "key": v,
                                                                       "default_percentage_allocation": 0, "feature": f})["id"]
          for v in ("blue", "green")}
    put_defaults(E, f, ENV_ID, {mv["blue"]: 33, mv["green"]: 33})
    log(f"[{name}] defaults before the experiment exists: {defaults(E, f)[1]}")
    m = call("POST", f"/environments/{E}/experiment-metrics/", {"name": f"purchase_{name}_{SUF}", "aggregation": "occurrence",
                                                                 "direction": "up", "definition": {"version": 1, "event": f"purchase_{name}"}})["id"]
    x = call("POST", f"/environments/{E}/experiments/", {
        "feature": f, "name": f"verify {name}", "hypothesis": "verify",
        "metrics": [{"metric": m, "expected_direction": "increase"}],
        "experiment_rollout": {"enabled": True, "rollout_percentage": rollout,
                               "feature_state_value": {"type": "string", "value": "control"},
                               "multivariate_feature_state_values": [{"multivariate_feature_option": mv["blue"], "percentage_allocation": 33},
                                                                     {"multivariate_feature_option": mv["green"], "percentage_allocation": 33}]}})["id"]
    log(f"[{name}] FINDING 1: defaults after experiment create: {defaults(E, f)[1]}")
    call("POST", f"/environments/{E}/experiments/{x}/start/")
    log(f"[{name}] defaults after start: {defaults(E, f)[1]}")
    exps[name] = {"feature": f"verify_{name}_{SUF}", "feature_id": f, "event": f"purchase_{name}", "id": x, "mv": mv}

fs_client = Flagsmith(environment_key=E, api_url=f"{API}/api/v1/", enable_events=True,
                      event_processor_config=EventProcessorConfig(events_api_url=f"{API}/api/", max_buffer_items=200,
                                                                  flush_interval_seconds=1))


def serve(name, prefix, n):
    return Counter(fs_client.get_identity_flags(f"{prefix}-{i:05d}").get_flag(exps[name]["feature"]).value for i in range(n))


# Finding 5 baseline: what a 50% rollout serves before the weights are restored.
log(f"[w] FINDING 5: served values for 300 identities, 50% rollout, defaults as Flagsmith left them: {dict(serve('w', 'w-before', 300))}")

for name in ("y", "z", "w"):
    e = exps[name]
    put_defaults(E, e["feature_id"], ENV_ID, {e["mv"]["blue"]: 33, e["mv"]["green"]: 33})
    log(f"[{name}] defaults after PUT restore (workaround): {defaults(E, e['feature_id'])[1]}")
log(f"[w] FINDING 5: served values for 300 new identities, 50% rollout, after the restore: {dict(serve('w', 'w-after', 300))}")

# Traffic: 300 identities each, exposures plus conversions, blue converting better.
rates = {"control": 0.10, "blue": 0.25, "green": 0.10}
for name in ("x", "y", "z"):
    seen, conv = Counter(), Counter()
    for i in range(300):
        ident = f"{name}-{i:05d}"
        v = fs_client.get_identity_flags(ident).get_flag(exps[name]["feature"]).value
        fs_client.track_exposure_event(exps[name]["feature"], identifier=ident, value=v)
        seen[v] += 1
        if (i * 7919) % 100 < rates[v] * 100:
            fs_client.track_event(exps[name]["event"], identifier=ident)
            conv[v] += 1
    log(f"[{name}] sent exposures {dict(seen)} conversions {dict(conv)}")
time.sleep(6)

first = {}
for name in ("x", "y", "z"):
    x = exps[name]["id"]
    call("POST", f"/environments/{E}/experiments/{x}/results/refresh/", show_body=True)
    call("POST", f"/environments/{E}/experiments/{x}/exposures/refresh/")
t_refresh = time.time()
for name in ("x", "y", "z"):
    first[name] = wait_computed(E, exps[name]["id"])
    log(f"[{name}] results after first refresh: {summary(first[name])}")
log("FINDING 1: compare [x] (defaults zeroed) with [y] and [z] (defaults restored) above")

# Finding 2: complete without a body, then with a decision.
for name, decision in (("y", "variant"), ("z", "control")):
    e = exps[name]
    root = f"/environments/{E}/experiments/{e['id']}"
    call("POST", f"{root}/complete/", ok=(400,), show_body=True)
    log(f"[{name}] FINDING 2: complete/ without rollout_decision is refused (body above)")
    log(f"[{name}] experiment before complete: {json.dumps(call('GET', root + '/'))[:900]}")
    body = {"rollout_decision": decision}
    if decision == "variant":
        body["rollout_variant"] = e["mv"]["blue"]
    t0 = time.time()
    call("POST", f"{root}/complete/", body, show_body=True)
    e["completed_at"] = t0
    log(f"[{name}] experiment after complete: {json.dumps(call('GET', root + '/'))[:900]}")
    log(f"[{name}] FINDING 2: defaults after complete with {decision}: {defaults(E, e['feature_id'])[1]}")
    log(f"[{name}] FINDING 2: served values for 200 new identities after complete: {dict(serve(name, name + '-after', 200))}")

# Finding 4: does completing trigger computation? Watch for 60 s without refreshing.
for name in ("y", "z"):
    r = results(E, exps[name]["id"])
    log(f"[{name}] FINDING 4: results right after complete: {summary(r)}")
time.sleep(60)
for name in ("y", "z"):
    r = results(E, exps[name]["id"])
    log(f"[{name}] FINDING 4: results 60 s after complete, no refresh requested: {summary(r)}")
    log(f"[{name}] same as_of as before complete: {r.get('as_of') == first[name].get('as_of')}")
    call("POST", f"/environments/{E}/experiments/{exps[name]['id']}/results/refresh/", ok=(202, 400, 429), show_body=True)
    log(f"[{name}] refresh straight after complete (inside the 5-minute window): status above")

# Finding 3: the next allowed refresh after completion.
wait = 305 - (time.time() - t_refresh)
log(f"waiting {wait:.0f} s for the next allowed refresh")
time.sleep(max(0, wait))
for name in ("y", "z"):
    x = exps[name]["id"]
    call("POST", f"/environments/{E}/experiments/{x}/results/refresh/", ok=(202, 400, 429), show_body=True)
for name in ("y", "z"):
    r = wait_computed(E, exps[name]["id"], after_as_of=first[name].get("as_of"), seconds=90)
    log(f"[{name}] FINDING 3: results after the first allowed refresh following complete: {summary(r)}")
    log(f"[{name}] defaults now: {defaults(E, exps[name]['feature_id'])[1]}")
log("done")
