"""Finding 5: writing the default weights back (the workaround for finding 1) is accepted while the experiment runs,
and it also changes what identities outside the rollout cohort are served when the rollout is below 100%.
Run: uv run python spike/repro/f5_weight_restore_outside_cohort.py   (about 1 minute)
"""

from _common import Repro

r = Repro("f5_weight_restore_outside_cohort")
e = r.experiment("half", rollout=50)
r.note(f"[half] RESULT 50% rollout, weights as Flagsmith left them, 300 identities: {r.serve(e, 'before', 300)}")
r.put_defaults(e["feature_id"], 33)
r.note(f"[half] default weights after PUT: {r.defaults(e['feature_id'])[1]}")
r.note(f"[half] RESULT 50% rollout, weights restored, 300 new identities: {r.serve(e, 'after', 300)}")
r.finish()
