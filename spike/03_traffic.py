"""Fire N stable identities: exposure via get_experiment_flag, conversion via track_event.
Usage: python 03_traffic.py <suffix> <start> <count>
Identity keys are stable (spike-<suffix>-<index>) so re-runs never quarantine anyone."""
import logging
import random
import sys
import time
from collections import Counter

from flagsmith import Flagsmith
from flagsmith.analytics import EventProcessorConfig
from fs import load

logging.basicConfig(level=logging.WARNING)
logging.getLogger("flagsmith").setLevel(logging.DEBUG)

s = load()
suffix, start, count = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
exp = s["experiments"][suffix]
RATES = {"control": 0.10, "blue": 0.25, "green": 0.12}

fs = Flagsmith(environment_key=s["env_key"], api_url="http://127.0.0.1:8000/api/v1/", enable_events=True,
               event_processor_config=EventProcessorConfig(events_api_url="http://127.0.0.1:8000/api/",
                                                           max_buffer_items=50, flush_interval_seconds=2))
rng = random.Random(42 + start)
seen, conv = Counter(), Counter()
for i in range(start, start + count):
    ident = f"spike-{suffix}-{i:05d}"
    if "--drop-control" in sys.argv:
        # Simulated logging bug: 60% of control identities never send their exposure event.
        v = fs.get_identity_flags(ident).get_flag(exp["flag"]).value
        if v == "control" and rng.random() < 0.6:
            continue
        fs.track_exposure_event(exp["flag"], identifier=ident, value=v)
    else:
        v = fs.get_experiment_flag(exp["flag"], identifier=ident).value
    seen[v] += 1
    if rng.random() < RATES.get(v, 0):
        fs.track_event(exp["metric_event"], identifier=ident)
        conv[v] += 1
time.sleep(6)  # let the buffered processor flush
print("exposures:", dict(seen))
print("conversions:", dict(conv))
