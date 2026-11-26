"""Export one proposal's decision-log rows, verbatim, to evidence/ so a reader can check every timing claim.

Usage: uv run python scripts/export_run.py <proposal_id>
Writes evidence/run-<flag>-p<id>.json (every row) and evidence/run-<flag>-p<id>.md (a readable table with the
gaps between recorded timestamps). Nothing is estimated: each gap is one recorded time minus another.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gavel import config  # noqa: E402
from gavel.store import Store  # noqa: E402


def main() -> None:
    pid = int(sys.argv[1])
    store = Store(config.load().db_path)
    proposal = store.proposal(pid)
    if proposal is None:
        sys.exit(f"no proposal {pid}")
    rows = store.log_rows(proposal_id=pid)
    flag = next((c["body"]["flag"] for c in proposal["planned_calls"] if c["step"] == "pr"),
                f"experiment-{proposal['experiment_id']}")
    out = config.ROOT / "evidence"
    out.mkdir(exist_ok=True)
    stem = f"run-{flag}-p{pid}"
    (out / f"{stem}.json").write_text(json.dumps({"proposal": {k: proposal[k] for k in (
        "id", "env_key", "experiment_id", "verdict", "recommendation", "winner_key", "planned_calls", "status", "created_at")},
        "decision_log": rows}, indent=2), encoding="utf-8")

    approved = next((r for r in rows if r["kind"] == "approved"), None)
    t0 = datetime.fromisoformat(approved["at"].replace("Z", "+00:00")) if approved else None
    lines = [f"# One real run: proposal {pid}, {flag}", "",
             f"Exported from the decision log by `scripts/export_run.py {pid}`. Raw rows: `{stem}.json`. "
             "Traffic was simulated (Flagsmith Python SDK); every Flagsmith call was real.", "",
             "| Recorded at (UTC) | After approval | Kind | Actor | Step or detail |", "|---|---|---|---|---|"]
    for r in rows:
        at = datetime.fromisoformat(r["at"].replace("Z", "+00:00"))
        gap = f"+{(at - t0).total_seconds():.3f} s" if t0 and at >= t0 else ""
        p = r["payload"]
        detail = p.get("step") or p.get("rule") or ""
        if r["kind"] == "intent":
            detail = f"{p.get('method')} {p.get('path', '').split('/experiments/')[-1]} {json.dumps(p.get('body'))}"
        if r["kind"] == "verified":
            detail = f"{p.get('step')} ok={p.get('ok')} ({p.get('source')})"
        lines.append(f"| {r['at']} | {gap} | {r['kind']} | {r['actor']} | {detail} |")
    (out / f"{stem}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote evidence/{stem}.json and evidence/{stem}.md")


if __name__ == "__main__":
    main()
