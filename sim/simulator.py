"""Simulated traffic through the official Flagsmith Python SDK. Everything it sends is labelled simulated in the UI.

Identity keys are gavel-<flag>-<00000>, contiguous and never reused, so nobody is accidentally quarantined.
Per-arm counters live in data/sim_state.json so fast-forward continues the sequence after a restart.
"""

import json
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flagsmith import Flagsmith
from flagsmith.analytics import EventProcessorConfig
from flagsmith.exceptions import FlagsmithAPIError

from sim.scenarios import SCENARIOS

LABEL = "Simulated traffic"
_lock = threading.Lock()


def _state_file(data_dir: Path) -> Path:
    return data_dir / "sim_state.json"


def load_state(data_dir: Path, env_key: str) -> dict:
    f = _state_file(data_dir)
    state = json.loads(f.read_text()) if f.exists() else {}
    return state.get(env_key, {})


def _save_state(data_dir: Path, env_key: str, env_state: dict) -> None:
    f = _state_file(data_dir)
    f.parent.mkdir(parents=True, exist_ok=True)
    # Only the current environment is kept; old resets are irrelevant to the sequence.
    f.write_text(json.dumps({env_key: env_state}, indent=1))


def _take(counter: dict, key: str, rate: float) -> bool:
    """Bresenham-style exact proportion: after n items, exactly round(rate * n) have been taken."""
    counter[key] = counter.get(key, 0) + 1
    taken_key = key + ":taken"
    if counter.get(taken_key, 0) < int(rate * counter[key] + 0.5):
        counter[taken_key] = counter.get(taken_key, 0) + 1
        return True
    return False


def sdk_urls(api_url: str) -> tuple[str, str]:
    """Where the SDK reads flags and sends events. Flagsmith Cloud uses its own edge and events hosts; self-hosted
    serves both from the API."""
    if api_url.rstrip("/") == "https://api.flagsmith.com":
        return "https://edge.api.flagsmith.com/api/v1/", "https://events.api.flagsmith.com/"
    return f"{api_url}/api/v1/", f"{api_url}/api/"


def send(api_url: str, env_key: str, flag: str, n: int, data_dir: Path, workers: int = 32) -> dict:
    """Send n new identities for one scenario. Returns what was sent per arm and how long it took."""
    # One send at a time: overlapping sends would reuse identity keys, and Flagsmith would quarantine them.
    with _lock:
        return _send(api_url, env_key, flag, n, data_dir, workers)


def _send(api_url: str, env_key: str, flag: str, n: int, data_dir: Path, workers: int) -> dict:
    scenario = SCENARIOS[flag]
    started = time.time()
    flags_url, events_url = sdk_urls(api_url)
    client = Flagsmith(environment_key=env_key, api_url=flags_url, enable_events=True,
                       event_processor_config=EventProcessorConfig(events_api_url=events_url,
                                                                   max_buffer_items=5000, flush_interval_seconds=1))
    env_state = load_state(data_dir, env_key)
    st = env_state.setdefault(flag, {"next_index": 0, "counters": {}})
    start = st["next_index"]
    st["next_index"] = start + n

    def serve(ident: str):
        # Retry a dropped connection; on Windows the localhost hop into WSL occasionally drops one of many.
        for attempt in range(3):
            try:
                return client.get_identity_flags(ident).get_flag(flag)
            except FlagsmithAPIError:
                if attempt == 2:
                    raise
                time.sleep(0.5 * (attempt + 1))

    idents = [f"gavel-{flag}-{i:05d}" for i in range(start, start + n)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        served = list(pool.map(serve, idents))

    sent, converted, dropped = Counter(), Counter(), 0
    counters = st["counters"]
    for ident, f in zip(idents, served, strict=True):
        arm = f.variant or str(f.value)
        if not (f.experiment and f.experiment.in_experiment):
            continue
        if arm == "control" and _take(counters, "drop", scenario["drop_control_exposures"]):
            dropped += 1
            continue
        client.track_exposure_event(flag, identifier=ident, value=arm, metadata={"experiment_id": f.experiment.id})
        sent[arm] += 1
        if _take(counters, arm, scenario["rates"].get(arm, 0.0)):
            client.track_event(scenario["event"], identifier=ident)
            converted[arm] += 1

    client._event_processor.flush()
    time.sleep(1.5)  # the SDK posts the batch on a worker thread
    _save_state(data_dir, env_key, env_state)
    return {"flag": flag, "label": LABEL, "identities": n, "exposures": dict(sent), "conversions": dict(converted),
            "dropped_control_exposures": dropped, "took_ms": int((time.time() - started) * 1000)}
