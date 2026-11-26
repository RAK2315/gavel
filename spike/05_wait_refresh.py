"""Wait out the 5-minute refresh throttle, refresh, then print SRM + inference.
Usage: python 05_wait_refresh.py <suffix>"""
import json
import sys
import time

import requests
from fs import BASE, load

s = load()
H = {"Authorization": f"Api-Key {s['org_api_key']}"}
root = f"{BASE}/environments/{s['env_key']}/experiments/{s['experiments'][sys.argv[1]]['experiment_id']}"
while True:
    r = requests.post(f"{root}/results/refresh/", headers=H)
    if r.status_code == 202:
        break
    wait = float(r.headers.get("Retry-After", 10))
    print("throttled, waiting", wait, flush=True)
    time.sleep(wait + 1)
requests.post(f"{root}/exposures/refresh/", headers=H)
t0 = time.time()
while True:
    res = requests.get(f"{root}/results/", headers=H).json()["results"]
    if res["as_of"] and res["as_of"] >= res["refresh_requested_at"]:
        break
    time.sleep(0.2)
print(f"computed {round(time.time() - t0, 2)}s after refresh accepted; as_of={res['as_of']}")
p = res["payload"]
print("srm_p_value:", p["srm_p_value"])
for m in p["metrics"]:
    print("variants:", m["variants"])
    print("inference:", json.dumps(m["inference"]))
print("exposures:", json.dumps(requests.get(f"{root}/exposures/", headers=H).json()["exposures"]["payload"])[:400])
