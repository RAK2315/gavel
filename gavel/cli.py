"""gavel: a small command line for GAVEL, for people and for agents. It talks only to gavel-api, like the console.

  uv run python -m gavel.cli status                 one line per experiment
  uv run python -m gavel.cli explain checkout_cta   the checks, the planned calls and how to reverse them
  uv run python -m gavel.cli approve 4 --as "Sam"   the same approval as the console's button
  uv run python -m gavel.cli log -n 10              the last decision-log rows

--json prints only the fields an agent needs. Exit codes for explain: 0 a proposal is ready for a person,
10 wait (not enough data or no decision yet), 20 refused (the data cannot be trusted), 2 error.
"""

import argparse
import json
import os
import sys

import httpx

API = os.environ.get("GAVEL_API_URL", "http://127.0.0.1:8010").rstrip("/")
EXIT_READY, EXIT_WAIT, EXIT_REFUSED, EXIT_ERROR = 0, 10, 20, 2
REFUSED = ("invalid",)
WAIT = ("insufficient_data", "inconclusive")


def _get(path: str):
    r = httpx.get(f"{API}/api{path}", timeout=10)
    if r.status_code >= 400:
        raise SystemExit(_fail(r))
    return r.json()


def _fail(r: httpx.Response) -> int:
    try:
        msg = r.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        msg = r.text[:200]
    print(f"gavel: {r.status_code} {msg}", file=sys.stderr)
    return EXIT_ERROR


def _why(e: dict) -> str:
    d = e["decision"]
    if d["refusal_reason"]:
        return d["refusal_reason"]
    checks = {c["check"]: c for c in d.get("checks", [])}
    deciding = next((c for c in checks.values() if c["status"] == "decided"), None)
    # With no deciding check the primary metric's line says the most: where the best variant stands.
    return (deciding or checks.get("primary") or {}).get("detail", "")


def _next(e: dict) -> str:
    if e["open_proposal_id"]:
        return f"approve #{e['open_proposal_id']}"
    if e["last_proposal"] and e["last_proposal"]["status"] == "executed":
        return "done"
    return "none" if e["decision"]["verdict"] in REFUSED else "wait"


def _summary(e: dict) -> dict:
    return {"flag": e["flag"], "experiment_id": e["id"], "status": e["status"], "verdict": e["decision"]["verdict"],
            "recommendation": e["decision"]["recommendation"], "winner": e["decision"]["winner_key"],
            "next": _next(e), "why": _why(e), "as_of": (e.get("latest") or {}).get("as_of"),
            "setup_warnings": [s["title"] for s in e.get("setup", []) if s["level"] == "warn"]}


def status(args) -> int:
    data = _get("/experiments")
    health = _get("/health")
    rows = [_summary(e) for e in data["experiments"]]
    if args.json:
        print(json.dumps({"actions_enabled": health["actions"]["enabled"], "experiments": rows}, separators=(",", ":")))
        return 0
    print(f"GAVEL, environment {data['env_key']}, actions {'on' if health['actions']['enabled'] else 'off'} "
          f"({health['actions']['flag']})")
    print(f"{'FLAG':<20} {'VERDICT':<18} {'NEXT':<12} WHY")
    for r in rows:
        verdict = r["verdict"] + (" (refused)" if r["verdict"] in REFUSED else "")
        why = r["why"] if len(r["why"]) <= 90 else r["why"][:87] + "..."
        print(f"{r['flag']:<20} {verdict:<18} {r['next']:<12} {why}")
    print("Numbers are Flagsmith's (flagsmith:get_experiment_results); GAVEL computes none.")
    return 0


def explain(args) -> int:
    data = _get("/experiments")
    e = next((x for x in data["experiments"] if x["flag"] == args.flag or str(x["id"]) == args.flag), None)
    if e is None:
        print(f"gavel: no experiment {args.flag!r}; try: {', '.join(x['flag'] for x in data['experiments'])}",
              file=sys.stderr)
        return EXIT_ERROR
    proposal = _get(f"/proposals/{e['open_proposal_id']}") if e["open_proposal_id"] else None
    calls = [{"step": c["step"], "kind": c["kind"], "call": f"{c['method']} {c['path']}", "body": c["body"],
              "undo": c.get("undo")} for c in (proposal or {}).get("planned_calls", [])]
    out = {**_summary(e), "checks": [{"check": c["check"], "status": c["status"], "detail": c["detail"]}
                                     for c in e["decision"].get("checks", [])],
           "planned_calls": calls, "setup": e.get("setup", []),
           "github_issue": (proposal or {}).get("github"), "proposal_id": e["open_proposal_id"]}
    code = EXIT_REFUSED if out["verdict"] in REFUSED else EXIT_READY if e["open_proposal_id"] else EXIT_WAIT
    if args.json:
        print(json.dumps(out, separators=(",", ":")))
        return code
    print(f"{e['flag']} (experiment {e['id']}, {e['status']}): {out['verdict']}, next: {out['next']}")
    for c in out["checks"]:
        print(f"  {c['status']:<11} {c['check']:<11} {c['detail']}")
    for s in out["setup"]:
        print(f"  setup: {s['title']}. {s['detail']}" + (f"\n    fix (you run it): {s['fix']}" if s["fix"] else ""))
    for c in calls:
        what = f"{c['call']} {json.dumps(c['body'])}" if c["kind"] == "flagsmith" else f"open a cleanup PR: {c['body']}"
        print(f"  will {what}")
        if c["undo"]:
            print(f"    to reverse (GAVEL does not): {c['undo']['what']}" + (f" {c['undo']['cli']}" if c["undo"]["cli"] else ""))
    if e["open_proposal_id"]:
        print(f"Approve: uv run python -m gavel.cli approve {e['open_proposal_id']} --as \"<your name>\"")
    return code


def approve(args) -> int:
    r = httpx.post(f"{API}/api/proposals/{args.proposal_id}/approve", json={"approver": args.as_}, timeout=10)
    if r.status_code >= 400:
        return _fail(r)
    print(json.dumps(r.json()) if args.json else f"Approved proposal #{args.proposal_id} as {args.as_}; running now.")
    return 0


def log(args) -> int:
    rows = _get("/log")[-args.n:]
    if args.json:
        print(json.dumps([{k: r[k] for k in ("seq", "at", "actor", "kind", "proposal_id")} for r in rows],
                         separators=(",", ":")))
        return 0
    for r in rows:
        print(f"{r['at'][11:23]} {r['actor']:<22} {r['kind']:<16} {json.dumps(r['payload'])[:100]}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gavel", description="GAVEL from the command line (talks to gavel-api).")
    ap.add_argument("--json", action="store_true", help="compact JSON for agents and scripts")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    p = sub.add_parser("explain")
    p.add_argument("flag", help="flag name or experiment id")
    p = sub.add_parser("approve")
    p.add_argument("proposal_id", type=int)
    p.add_argument("--as", dest="as_", required=True, help="your name, recorded in the decision log")
    p = sub.add_parser("log")
    p.add_argument("-n", type=int, default=10)
    args = ap.parse_args(argv)
    try:
        return {"status": status, "explain": explain, "approve": approve, "log": log}[args.cmd](args)
    except httpx.HTTPError as e:
        print(f"gavel: gavel-api is not answering at {API} ({type(e).__name__})", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
