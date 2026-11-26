"""Finding 3: after complete/, the final results read srm_p_value null, even with the weights restored during the
run. The rollout decision rewrote the defaults (100/0 for a variant, 0/0 for control) and removed the rollout
override, and the final computation reads its expected split from those defaults.
Run: uv run python spike/repro/f3_final_srm_null_after_complete.py   (about 7 minutes: one 5-minute refresh wait)
"""

import time

from _common import REFRESH_LIMIT_SECONDS, Repro

r = Repro("f3_final_srm_null_after_complete")
variant, control = r.experiment("variant_decision"), r.experiment("control_decision")
for e in (variant, control):
    r.put_defaults(e["feature_id"], 33)
    r.traffic(e)
time.sleep(6)
t0 = min(r.refresh(e) for e in (variant, control))
before = {}
for e in (variant, control):
    before[e["label"]] = r.wait_computed(e)
    r.note(f"[{e['label']}] RESULT while running: {r.summary(before[e['label']])}")
r.call("POST", f"{variant['root']}/complete/", {"rollout_decision": "variant", "rollout_variant": variant["mv"]["blue"]})
r.call("POST", f"{control['root']}/complete/", {"rollout_decision": "control"})
for e in (variant, control):
    r.note(f"[{e['label']}] default weights after complete: {r.defaults(e['feature_id'])[1]}")
wait = REFRESH_LIMIT_SECONDS + 5 - (time.time() - t0)
r.note(f"waiting {wait:.0f} s for the next allowed refresh")
time.sleep(max(0, wait))
for e in (variant, control):
    r.refresh(e)
for e in (variant, control):
    r.note(f"[{e['label']}] RESULT final: {r.summary(r.wait_computed(e, after_as_of=before[e['label']]['as_of']))}")
r.finish()
