"""Finding 2: complete/ requires rollout_decision, writes it to the flag's environment default, and removes the
experiment's rollout override, so every identity is then served the decision.
Run: uv run python spike/repro/f2_complete_requires_rollout_decision.py   (about 1 minute)
"""

import json

from _common import Repro

r = Repro("f2_complete_requires_rollout_decision")
e = r.experiment("ship")
r.put_defaults(e["feature_id"], 33)
r.note(f"[ship] served before complete, 200 identities: {r.serve(e, 'before', 200)}")
r.call("POST", f"{e['root']}/complete/", ok=(400,), show=True)
r.note("[ship] RESULT complete/ without a body is refused (response above)")
r.call("POST", f"{e['root']}/complete/", {"rollout_decision": "variant", "rollout_variant": e["mv"]["blue"]}, show=False)
exp = r.call("GET", f"{e['root']}/")
r.note("[ship] RESULT experiment after complete: "
       + json.dumps({k: exp.get(k) for k in ("status", "rollout_decision", "rollout_variant", "experiment_rollout", "ended_at")}))
r.note(f"[ship] RESULT default weights after complete: {r.defaults(e['feature_id'])[1]} (blue is {e['mv']['blue']})")
r.note(f"[ship] RESULT served after complete, 200 new identities: {r.serve(e, 'after', 200)}")
r.call("POST", f"{e['root']}/complete/", {"rollout_decision": "variant", "rollout_variant": e["mv"]["blue"]}, ok=(400,),
       show=True)
r.note("[ship] a second complete is refused (response above)")
r.finish()
