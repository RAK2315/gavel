"""Ship sequence on experiment b: final refresh -> rollout winner 100% -> complete -> verify serving -> post-complete refresh."""
import json
import subprocess
import sys
import time
from collections import Counter

import requests
from flagsmith import Flagsmith
from fs import BASE, load

s = load()
H = {"Authorization": f"Api-Key {s['org_api_key']}", "Content-Type": "application/json"}
E = s["env_key"]
x = s["experiments"]["b"]
root = f"{BASE}/environments/{E}/experiments/{x['experiment_id']}"

# 1. healthy SRM value now that default weights are set
print(subprocess.run([sys.executable, "05_wait_refresh.py", "b"], capture_output=True, text=True).stdout)

fs = Flagsmith(environment_key=E, api_url="http://127.0.0.1:8000/api/v1/")
served = lambda: Counter(fs.get_identity_flags(f"spike-b-{i:05d}").get_flag(x["flag"]).value for i in range(60))
print("served before:", served())

# 2. winner to 100% while still running
winner = x["mv"]["blue"]
other = x["mv"]["green"]
t0 = time.time()
r = requests.patch(f"{root}/rollout/", headers=H, data=json.dumps({
    "enabled": True, "rollout_percentage": 100, "feature_state_value": {"type": "string", "value": "control"},
    "multivariate_feature_state_values": [{"multivariate_feature_option": winner, "percentage_allocation": 100},
                                          {"multivariate_feature_option": other, "percentage_allocation": 0}]}))
print("PATCH rollout winner=100:", r.status_code)
# 3. complete
r = requests.post(f"{root}/complete/", headers=H)
print("complete:", r.status_code, r.json().get("status"), f"{round(time.time() - t0, 2)}s after rollout")
time.sleep(3)
print("served after:", served())

# 4. can we get final results after completion?
r = requests.post(f"{root}/results/refresh/", headers=H)
print("refresh after complete:", r.status_code, r.text[:150])
res = requests.get(f"{root}/results/", headers=H).json()["results"]
print("is_final:", res["is_final"], "as_of:", res["as_of"])
