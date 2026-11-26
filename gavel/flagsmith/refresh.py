"""The client-side refresh ledger. Flagsmith allows one refresh per experiment every 300 s and computes nothing
on its own, so GAVEL asks exactly when it is allowed to, and remembers across restarts (it is stored in SQLite)."""

from datetime import datetime

from gavel import times
from gavel.flagsmith.writes import Writer
from gavel.store import Store

REFRESH_LIMIT_SECONDS = 300
FAR_FUTURE = "9999-12-31T00:00:00.000000Z"
KINDS = ("results", "exposures")


def next_allowed(store: Store, env_key: str, experiment_id: int) -> str | None:
    rows = [store.ledger(env_key, experiment_id, k) for k in KINDS]
    return max((r["next_allowed_at"] for r in rows if r), default=None)


def last_refresh(store: Store, env_key: str, experiment_id: int) -> str | None:
    rows = [store.ledger(env_key, experiment_id, k) for k in KINDS]
    stamps = [r["last_refresh_at"] for r in rows if r and r["last_refresh_at"]]
    return min(stamps) if len(stamps) == len(KINDS) else None


async def refresh_due(writer: Writer, store: Store, env_key: str, experiment_id: int, now: datetime) -> dict[str, str]:
    """Ask Flagsmith to recompute whichever of results and exposures are due. Returns the state per kind."""
    out = {}
    for kind in KINDS:
        row = store.ledger(env_key, experiment_id, kind)
        if row and (row["next_allowed_at"] > times.iso(now) or row["last_status"] == 400):
            out[kind] = "final" if row["last_status"] == 400 else "not_due"
            continue
        result = await writer.refresh(env_key, experiment_id, kind)
        if result.state == "accepted":
            store.set_ledger(env_key, experiment_id, kind, times.iso(times.later(now, REFRESH_LIMIT_SECONDS)),
                             result.status, last_refresh_at=times.iso(now))
        elif result.state == "throttled":
            store.set_ledger(env_key, experiment_id, kind, times.iso(times.later(now, result.retry_after)), 429)
        else:
            store.set_ledger(env_key, experiment_id, kind, FAR_FUTURE, 400)
        out[kind] = result.state
    return out
