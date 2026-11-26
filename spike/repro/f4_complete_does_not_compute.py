"""Finding 4: completing an experiment does not compute its results. The last pre-completion snapshot stays, with
is_final false, until the next refresh the 5-minute limit allows.
Run: uv run python spike/repro/f4_complete_does_not_compute.py   (about 7 minutes)
"""

import time

from _common import REFRESH_LIMIT_SECONDS, Repro

r = Repro("f4_complete_does_not_compute")
e = r.experiment("lifecycle")
r.put_defaults(e["feature_id"], 33)
r.traffic(e)
time.sleep(6)
t0 = r.refresh(e)
first = r.wait_computed(e)
r.note(f"[lifecycle] before complete: {r.summary(first)}")
r.call("POST", f"{e['root']}/complete/", {"rollout_decision": "variant", "rollout_variant": e["mv"]["blue"]})
ended = r.call("GET", f"{e['root']}/")["ended_at"]
r.note(f"[lifecycle] completed, ended_at={ended}")
for wait in (5, 60):
    time.sleep(wait if wait == 5 else 55)
    now = r.results(e)
    r.note(f"[lifecycle] RESULT {wait} s after complete, no refresh requested: {r.summary(now)}; "
           f"as_of unchanged: {now.get('as_of') == first.get('as_of')}")
r.call("POST", f"{e['root']}/results/refresh/", ok=(429,), show=True)
r.note("[lifecycle] RESULT a refresh right after complete is throttled (response above)")
time.sleep(max(0, REFRESH_LIMIT_SECONDS + 5 - (time.time() - t0)))
r.refresh(e)
r.note(f"[lifecycle] RESULT after the next allowed refresh: {r.summary(r.wait_computed(e, after_as_of=first['as_of']))}")
r.call("POST", f"{e['root']}/results/refresh/", ok=(400,), show=True)
r.note("[lifecycle] refresh once final (response above)")
r.finish()
