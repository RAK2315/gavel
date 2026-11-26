"""Finding 1: creating an experiment sets the flag's default variant weights to 0, and srm_p_value is then null.

Two identical experiments get the same traffic. On "as_left" the weights stay as Flagsmith leaves them; on "restored"
they are written back to 33/33 after start. Only the restored one gets an SRM value.
Run: uv run python spike/repro/f1_srm_null_while_running.py   (about 2 minutes)
"""

import time

from _common import Repro

r = Repro("f1_srm_null_while_running")
as_left, restored = r.experiment("as_left"), r.experiment("restored")
r.put_defaults(restored["feature_id"], 33)
r.note(f"[restored] default weights after PUT: {r.defaults(restored['feature_id'])[1]}")
for e in (as_left, restored):
    r.traffic(e)
time.sleep(6)
for e in (as_left, restored):
    r.refresh(e)
for e in (as_left, restored):
    r.note(f"[{e['label']}] RESULT {r.summary(r.wait_computed(e))}")
r.finish()
