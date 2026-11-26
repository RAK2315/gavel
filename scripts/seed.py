"""Recreate the demo from scratch: a fresh environment, six flags, six running experiments, simulated traffic.
Also makes sure GAVEL's own off switch exists and is on: flag gavel_actions_enabled in environment "gavel control".

Flags and keyed variants are created with the Flagsmith CLI (container), and the CLI also restores the default
variant weights after each experiment starts. Creating an experiment resets those weights to 0, which silently
switches off Flagsmith's SRM check (docs/SPIKE.md, behaviour c). Everything else uses the Admin API.
"""

import os
import shlex
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import ROOT, Admin, read_env, wait_for_flagsmith, write_env  # noqa: E402

from gavel import config, pr_writer, times  # noqa: E402
from gavel.flagsmith.switch import FLAG as SWITCH_FLAG  # noqa: E402
from gavel.store import Store  # noqa: E402
from sim import simulator  # noqa: E402
from sim.scenarios import SCENARIOS  # noqa: E402

CLI_IMAGE = "ghcr.io/flagsmith/flagsmith-cli@sha256:405f38b7517c56811055bc45fe3e8d6fd36ba25963e76fbcbe1dbdc955120a32"
REFRESH_LIMIT_SECONDS = 300
CONTROL_ENV_NAME = "gavel control"


def cli(env: dict, *args: str) -> str:
    """Run one `flagsmith` CLI command in the pinned container, against the local API."""
    host_url = env["FLAGSMITH_API_URL"]
    host = host_url.split("://", 1)[1].replace(".", "_").replace(":", "_")
    cmd = shlex.split(env.get("DOCKER_CMD") or "docker") + [
        "run", "--rm", "--network", "host",
        "-e", f"FLAGSMITH_API_URL={host_url}", "-e", f"FLAGSMITH_API_KEY_{host}={env['FLAGSMITH_ORG_API_KEY']}",
        "-e", "FLAGSMITH_NO_INPUT=1", CLI_IMAGE, *args]
    print("  flagsmith " + " ".join(args))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"Flagsmith CLI failed: {r.stdout}{r.stderr}")
    return r.stdout


def split_for(variants: list[str]) -> dict[str, int]:
    share = 100 // (len(variants) + 1)
    return {v: share for v in variants}


def main() -> None:
    t0 = time.time()
    env = read_env()
    api, project = env["FLAGSMITH_API_URL"], env["FLAGSMITH_PROJECT_ID"]
    if not env.get("FLAGSMITH_ORG_API_KEY"):
        sys.exit("No FLAGSMITH_ORG_API_KEY in .env. Run scripts/bootstrap.py first.")
    wait_for_flagsmith(api)
    admin = Admin(api, auth=f"Api-Key {env['FLAGSMITH_ORG_API_KEY']}")
    # The Organisation API key cannot create or delete environments on this plan, so a user token does that.
    token = Admin(api, auth="", quiet=True).call("POST", "/auth/login/", {"email": env["FLAGSMITH_ADMIN_EMAIL"],
                                                                         "password": env["FLAGSMITH_ADMIN_PASSWORD"]})["key"]
    user = Admin(api, auth=f"Token {token}")

    print("1. Remove the previous demo")
    if env.get("FLAGSMITH_ENV_KEY"):
        user.call("DELETE", f"/environments/{env['FLAGSMITH_ENV_KEY']}/", ok=(204, 404))
    for f in admin.call("GET", f"/projects/{project}/features/?page_size=100")["results"]:
        if f["name"] in SCENARIOS:
            admin.call("DELETE", f"/projects/{project}/features/{f['id']}/", ok=(204, 404))

    print("1b. GAVEL's off switch: environment 'gavel control', flag gavel_actions_enabled, turned on")
    control = next((e for e in user.call("GET", f"/environments/?project={project}")["results"]
                    if e["name"] == CONTROL_ENV_NAME), None)
    if control is None:
        control = user.call("POST", "/environments/", {"name": CONTROL_ENV_NAME, "project": int(project)})
    features = {f["name"]: f for f in admin.call("GET", f"/projects/{project}/features/?page_size=100")["results"]}
    if SWITCH_FLAG not in features:
        cli(env, "feature", "create", SWITCH_FLAG, "--project", project, "--enabled",
            "--description", "GAVEL may make its approved writes only while this is on (read before every step).")
        features = {f["name"]: f for f in admin.call("GET", f"/projects/{project}/features/?page_size=100")["results"]}
    switch_fs = admin.call("GET", f"/environments/{control['api_key']}/featurestates/?feature={features[SWITCH_FLAG]['id']}")
    admin.call("PATCH", f"/environments/{control['api_key']}/featurestates/{switch_fs['results'][0]['id']}/", {"enabled": True})
    write_env({"FLAGSMITH_CONTROL_ENV_KEY": control["api_key"]})

    settings = config.load()
    closed = pr_writer.close_demo_prs(settings.demo_app_path, settings.demo_app_remote)
    if closed:
        print(f"  closed {len(closed)} open cleanup PRs from earlier takes")

    print("2. Fresh environment with Flagsmith's own Postgres as the event warehouse")
    new_env = user.call("POST", "/environments/", {"name": f"demo {datetime.now():%d %b %H:%M:%S}", "project": int(project)})
    E = new_env["api_key"]
    admin.call("POST", f"/environments/{E}/warehouse-connections/",
               {"warehouse_type": "postgres", "name": "flagsmith-db", "config": {"source": "flagsmith_database"}})

    print("3. Flags and keyed variants through the Flagsmith CLI")
    for flag, sc in SCENARIOS.items():
        cli(env, "feature", "create", flag, "--project", project, "--value", "control", "--enabled",
            "--description", sc["title"])
        for v in sc["variants"]:
            cli(env, "feature", "variant", "add", flag, "--project", project, "--value", v, "--key", v, "--weight", "0")
    features = {f["name"]: f for f in admin.call("GET", f"/projects/{project}/features/?page_size=100")["results"]}

    print("4. Metrics and experiments, then start")
    experiments = {}
    for flag, sc in SCENARIOS.items():
        feat = features[flag]
        options = {o["key"]: o["id"] for o in feat["multivariate_options"]}
        if set(options) != set(sc["variants"]):
            sys.exit(f"Variant keys did not persist for {flag}: {options}")
        metric = admin.call("POST", f"/environments/{E}/experiment-metrics/", {
            "name": sc["event"], "aggregation": "occurrence", "direction": "up",
            "definition": {"version": 1, "event": sc["event"]}})
        split = split_for(sc["variants"])
        exp = admin.call("POST", f"/environments/{E}/experiments/", {
            "feature": feat["id"], "name": sc["title"], "hypothesis": sc["hypothesis"],
            "metrics": [{"metric": metric["id"], "expected_direction": "increase"}],
            "experiment_rollout": {"enabled": True, "rollout_percentage": 100,
                                   "feature_state_value": {"type": "string", "value": "control"},
                                   "multivariate_feature_state_values": [
                                       {"multivariate_feature_option": options[v], "percentage_allocation": split[v]}
                                       for v in sc["variants"]]}})
        admin.call("POST", f"/environments/{E}/experiments/{exp['id']}/start/")
        experiments[flag] = exp["id"]

    print("5. Restore default variant weights through the CLI (Flagsmith zeroes them at experiment create)")
    for flag, sc in SCENARIOS.items():
        if not sc.get("restore_default_weights", True):
            print(f"  {flag}: left at 0 on purpose (the setup check should spot it)")
            continue
        weights = [a for v, w in split_for(sc["variants"]).items() for a in ("--weight", f"{v}={w}")]
        cli(env, "flag", "update", flag, "--project", project, "--environment", E, *weights, "--yes")
        fs = admin.call("GET", f"/environments/{E}/featurestates/?feature={features[flag]['id']}")["results"][0]
        got = sorted(m["percentage_allocation"] for m in fs["multivariate_feature_state_values"])
        if got != sorted(split_for(sc["variants"]).values()):
            sys.exit(f"Default weights for {flag} are {got}; the SRM check would stay off.")

    print("6. Simulated traffic (labelled simulated everywhere)")
    data_dir = ROOT / "data"
    for flag, sc in SCENARIOS.items():
        r = simulator.send(api, E, flag, sc["seed_identities"], data_dir)
        print(f"  {flag}: exposures {r['exposures']} conversions {r['conversions']}"
              + (f" dropped control exposures {r['dropped_control_exposures']}" if r["dropped_control_exposures"] else "")
              + f" ({r['took_ms']} ms)")
    time.sleep(2)

    print("7. First refresh. Flagsmith computes nothing until something asks it to.")
    store = Store(Path(os.environ.get("GAVEL_DB_PATH") or ROOT / env.get("GAVEL_DB_PATH", "data/gavel.db")))
    refreshed_at = times.now()
    for exp_id in experiments.values():
        for kind in ("results", "exposures"):
            admin.call("POST", f"/environments/{E}/experiments/{exp_id}/{kind}/refresh/", ok=(202,))
            store.set_ledger(E, exp_id, kind, times.iso(times.later(refreshed_at, REFRESH_LIMIT_SECONDS)), 202,
                             last_refresh_at=times.iso(refreshed_at))

    # Only now point gavel-api at the new environment, so its watch loop never races the first refresh above.
    write_env({"FLAGSMITH_ENV_KEY": E})
    ready = datetime.now() + timedelta(seconds=REFRESH_LIMIT_SECONDS)
    print(f"\nDemo environment {E} seeded in {time.time() - t0:.0f} s.")
    print(f"hero take ready at {ready:%H:%M:%S}")


if __name__ == "__main__":
    main()
