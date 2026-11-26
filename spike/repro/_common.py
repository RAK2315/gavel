"""Shared helpers for the reproduction scripts. Each script makes a fresh environment, logs every Admin API call and
every observation to spike/repro/logs/<script>.txt, and deletes the environment when it is done.

Needs a running self-hosted Flagsmith and the .env written by `make setup` (Organisation API key, admin login).
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
from flagsmith import Flagsmith
from flagsmith.analytics import EventProcessorConfig

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from common import read_env  # noqa: E402

REFRESH_LIMIT_SECONDS = 300


class Repro:
    def __init__(self, name: str):
        env = read_env()
        self.api = env["FLAGSMITH_API_URL"].rstrip("/")
        (ROOT / "spike" / "repro" / "logs").mkdir(exist_ok=True)
        self.log_file = open(ROOT / "spike" / "repro" / "logs" / f"{name}.txt", "w", encoding="utf-8")
        self.org = httpx.Client(base_url=self.api + "/api/v1", timeout=30,
                                headers={"Authorization": f"Api-Key {env['FLAGSMITH_ORG_API_KEY']}"})
        token = httpx.post(f"{self.api}/api/v1/auth/login/", json={"email": env["FLAGSMITH_ADMIN_EMAIL"],
                                                                  "password": env["FLAGSMITH_ADMIN_PASSWORD"]}).json()["key"]
        self.user = httpx.Client(base_url=self.api + "/api/v1", timeout=30, headers={"Authorization": f"Token {token}"})
        self.project = int(env["FLAGSMITH_PROJECT_ID"])
        self.note(f"Flagsmith at {self.api}")
        created = self.call("POST", "/environments/", {"name": f"repro-{name}-{int(time.time())}", "project": self.project},
                            client=self.user)
        self.env, self.env_id = created["api_key"], created["id"]
        self.suffix = str(int(time.time()))[-5:]
        self.call("POST", f"/environments/{self.env}/warehouse-connections/",
                  {"warehouse_type": "postgres", "name": "flagsmith-db", "config": {"source": "flagsmith_database"}})
        self.note(f"fresh environment {self.env}")
        self.sdk = Flagsmith(environment_key=self.env, api_url=f"{self.api}/api/v1/", enable_events=True,
                             event_processor_config=EventProcessorConfig(events_api_url=f"{self.api}/api/",
                                                                         max_buffer_items=200, flush_interval_seconds=1))

    def note(self, msg: str) -> None:
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        print(line, flush=True)
        print(line, file=self.log_file, flush=True)

    def call(self, method, path, body=None, ok=(200, 201, 202, 204), client=None, show=False, quiet=False):
        r = (client or self.org).request(method, path, json=body)
        if not quiet:
            line = f"{method} /api/v1{path} -> {r.status_code}"
            if body is not None:
                line += f"  body={json.dumps(body)}"
            if show or r.status_code not in ok:
                line += f"\n    response={r.text[:700]}"
            self.note(line)
        if r.status_code not in ok:
            raise SystemExit("unexpected status, stopping")
        try:
            return r.json() if r.content else None
        except ValueError:
            return r.text[:100]

    def defaults(self, feature_id: int) -> tuple[dict, dict]:
        fs = self.call("GET", f"/environments/{self.env}/featurestates/?feature={feature_id}")["results"][0]
        return fs, {m["multivariate_feature_option"]: m["percentage_allocation"] for m in fs["multivariate_feature_state_values"]}

    def put_defaults(self, feature_id: int, weight: float) -> None:
        fs, _ = self.defaults(feature_id)
        self.call("PUT", f"/environments/{self.env}/featurestates/{fs['id']}/", {
            "id": fs["id"], "feature": feature_id, "environment": self.env_id, "enabled": fs["enabled"],
            "feature_state_value": fs["feature_state_value"],
            "multivariate_feature_state_values": [dict(m, percentage_allocation=weight)
                                                  for m in fs["multivariate_feature_state_values"]]})

    def experiment(self, label: str, rollout: float = 100) -> dict:
        """A flag with control plus variants blue and green (33/33 defaults), a metric, and a started experiment."""
        f = self.call("POST", f"/projects/{self.project}/features/", {
            "name": f"repro_{label}_{self.suffix}", "type": "STANDARD", "initial_value": "control", "default_enabled": True})["id"]
        mv = {v: self.call("POST", f"/projects/{self.project}/features/{f}/mv-options/", {
            "type": "unicode", "string_value": v, "key": v, "default_percentage_allocation": 0, "feature": f})["id"]
              for v in ("blue", "green")}
        self.put_defaults(f, 33)
        self.note(f"[{label}] default weights before the experiment exists: {self.defaults(f)[1]}")
        m = self.call("POST", f"/environments/{self.env}/experiment-metrics/", {
            "name": f"purchase_{label}_{self.suffix}", "aggregation": "occurrence", "direction": "up",
            "definition": {"version": 1, "event": f"purchase_{label}"}})["id"]
        x = self.call("POST", f"/environments/{self.env}/experiments/", {
            "feature": f, "name": f"repro {label}", "hypothesis": "repro",
            "metrics": [{"metric": m, "expected_direction": "increase"}],
            "experiment_rollout": {"enabled": True, "rollout_percentage": rollout,
                                   "feature_state_value": {"type": "string", "value": "control"},
                                   "multivariate_feature_state_values": [
                                       {"multivariate_feature_option": mv["blue"], "percentage_allocation": 33},
                                       {"multivariate_feature_option": mv["green"], "percentage_allocation": 33}]}})["id"]
        self.note(f"[{label}] default weights after experiment create: {self.defaults(f)[1]}")
        self.call("POST", f"/environments/{self.env}/experiments/{x}/start/")
        self.note(f"[{label}] default weights after start: {self.defaults(f)[1]}")
        return {"label": label, "flag": f"repro_{label}_{self.suffix}", "feature_id": f, "event": f"purchase_{label}",
                "id": x, "mv": mv, "root": f"/environments/{self.env}/experiments/{x}"}

    def serve(self, e: dict, prefix: str, n: int) -> dict:
        return dict(Counter(self.sdk.get_identity_flags(f"{prefix}-{i:05d}").get_flag(e["flag"]).value for i in range(n)))

    def traffic(self, e: dict, n: int = 300) -> None:
        """n identities: an exposure each, and a conversion at a fixed rate per arm (blue converts more)."""
        rates = {"control": 10, "blue": 25, "green": 10}
        seen, conv = Counter(), Counter()
        for i in range(n):
            ident = f"{e['label']}-{i:05d}"
            v = self.sdk.get_identity_flags(ident).get_flag(e["flag"]).value
            self.sdk.track_exposure_event(e["flag"], identifier=ident, value=v)
            seen[v] += 1
            if (i * 7919) % 100 < rates[v]:
                self.sdk.track_event(e["event"], identifier=ident)
                conv[v] += 1
        self.note(f"[{e['label']}] sent exposures {dict(seen)} conversions {dict(conv)}")

    def refresh(self, e: dict, ok=(202,)) -> int:
        self.call("POST", f"{e['root']}/results/refresh/", ok=ok, show=True)
        self.call("POST", f"{e['root']}/exposures/refresh/", ok=ok + (429,))
        return int(time.time())

    def results(self, e: dict) -> dict | None:
        return self.call("GET", f"{e['root']}/results/")["results"]

    def wait_computed(self, e: dict, after_as_of=None, seconds: int = 90) -> dict | None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            r = self.results(e)
            if r and r.get("payload") and r.get("as_of") != after_as_of:
                return r
            time.sleep(2)
        return self.results(e)

    @staticmethod
    def summary(r: dict | None) -> str:
        if not r or not r.get("payload"):
            return f"no payload: {json.dumps(r)[:200]}"
        p = r["payload"]
        m = p["metrics"][0]
        n = {k: v["n"] for k, v in m["variants"].items()}
        ctw = {k: (round(v["chance_to_win"], 4) if v else None) for k, v in (m.get("inference") or {}).items()}
        return f"srm_p_value={p.get('srm_p_value')} is_final={r.get('is_final')} as_of={r.get('as_of')} n={n} chance_to_win={ctw}"

    def finish(self) -> None:
        self.call("DELETE", f"/environments/{self.env}/", client=self.user, ok=(204, 404))
        self.note("done; environment deleted")
