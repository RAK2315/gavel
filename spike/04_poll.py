"""Request results+exposures refresh, then poll GET until non-null. Prints elapsed seconds.
Usage: python 04_poll.py <suffix> [--no-refresh]"""
import json
import sys
import time

import requests
from fs import BASE, load

s = load()
A = {"Authorization": f"Api-Key {s['org_api_key']}", "Content-Type": "application/json"}
E = s["env_key"]
x = s["experiments"][sys.argv[1]]["experiment_id"]
root = f"{BASE}/environments/{E}/experiments/{x}"

wh = requests.get(f"{BASE}/environments/{E}/warehouse-connections/", headers=A).json()[0]
print("warehouse:", {k: wh.get(k) for k in ("status", "total_events_received", "unique_events_count", "last_event_received_at")})

if "--no-refresh" not in sys.argv:
    for kind in ("results", "exposures"):
        r = requests.post(f"{root}/{kind}/refresh/", headers=A)
        print(f"POST {kind}/refresh ->", r.status_code, r.text[:200])

t0 = time.time()
got = {}
while time.time() - t0 < 600 and len(got) < 2:
    for kind in ("results", "exposures"):
        if kind in got:
            continue
        body = requests.get(f"{root}/{kind}/", headers=A).json()
        inner = body.get(kind)
        if inner and inner.get("computed_at" if "computed_at" in inner else "last_computed_at", True) and inner != {}:
            # treat "non-null with any summary content" as populated
            got[kind] = (round(time.time() - t0, 1), inner)
    time.sleep(1)

for kind, (secs, inner) in got.items():
    print(f"\n=== {kind} non-null after {secs}s ===")
    print(json.dumps(inner, indent=1)[:4000])
if len(got) < 2:
    print("TIMEOUT; still null:", [k for k in ("results", "exposures") if k not in got])
