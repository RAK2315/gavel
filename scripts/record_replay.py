"""Record one frame of the judge replay: every gavel-api response the console reads, captured from a live run.

  uv run python scripts/record_replay.py before   # with a proposal open on the approval card
  (approve it in the console)
  uv run python scripts/record_replay.py after    # once the run is done

Frames are written to evidence/replay/<frame>.json. gavel/replay.py serves them with a permanent "replay" label.
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

API = "http://127.0.0.1:8010/api"
OUT = Path(__file__).resolve().parent.parent / "evidence" / "replay"


def main() -> None:
    frame = sys.argv[1] if len(sys.argv) > 1 else "before"
    get = lambda path: httpx.get(API + path, timeout=20).raise_for_status().json()  # noqa: E731
    responses = {p: get(p) for p in ("/health", "/experiments", "/log", "/policy", "/sim/status")}
    proposal_ids = set()
    for e in responses["/experiments"]["experiments"]:
        responses[f"/experiments/{e['id']}/observations"] = get(f"/experiments/{e['id']}/observations")
        proposal_ids |= {i for i in (e["open_proposal_id"], (e["last_proposal"] or {}).get("id")) if i}
    for pid in sorted(proposal_ids):
        responses[f"/proposals/{pid}"] = get(f"/proposals/{pid}")
    OUT.mkdir(parents=True, exist_ok=True)
    recorded_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    (OUT / f"{frame}.json").write_text(json.dumps({"recorded_at": recorded_at, "responses": responses}, indent=1),
                                       encoding="utf-8", newline="\n")
    print(f"wrote evidence/replay/{frame}.json: {len(responses)} responses, proposals {sorted(proposal_ids)}")


if __name__ == "__main__":
    main()
