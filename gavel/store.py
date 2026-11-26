"""The only module that touches SQLite. The decision log is append-only, enforced by triggers in schema.sql."""

import json
import sqlite3
import threading
from pathlib import Path

from gavel import times

SCHEMA = Path(__file__).with_name("schema.sql")


class Store:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        self.db.executescript(SCHEMA.read_text(encoding="utf-8"))

    def _all(self, sql: str, args=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def _one(self, sql: str, args=()) -> dict | None:
        rows = self._all(sql, args)
        return rows[0] if rows else None

    def _run(self, sql: str, args=()) -> int:
        with self.lock:
            return self.db.execute(sql, args).lastrowid

    # refresh ledger

    def ledger(self, env_key: str, experiment_id: int, kind: str) -> dict | None:
        return self._one("SELECT * FROM refresh_ledger WHERE env_key=? AND experiment_id=? AND kind=?",
                         (env_key, experiment_id, kind))

    def set_ledger(self, env_key: str, experiment_id: int, kind: str, next_allowed_at: str, status: int,
                   last_refresh_at: str | None = None) -> None:
        self._run("""INSERT INTO refresh_ledger (env_key, experiment_id, kind, next_allowed_at, last_refresh_at, last_status)
                     VALUES (?, ?, ?, ?, ?, ?)
                     ON CONFLICT (env_key, experiment_id, kind) DO UPDATE SET
                       next_allowed_at = excluded.next_allowed_at, last_status = excluded.last_status,
                       last_refresh_at = COALESCE(excluded.last_refresh_at, refresh_ledger.last_refresh_at)""",
                  (env_key, experiment_id, kind, next_allowed_at, last_refresh_at, status))

    # observations

    def add_observation(self, env_key: str, experiment_id: int, results: dict | None, exposures: dict | None) -> int:
        return self._run("""INSERT INTO observation (env_key, experiment_id, observed_at, results_json, exposures_json,
                            results_as_of, is_final) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                         (env_key, experiment_id, times.iso(times.now()), json.dumps(results), json.dumps(exposures),
                          (results or {}).get("as_of"), int(bool((results or {}).get("is_final")))))

    def latest_observation(self, env_key: str, experiment_id: int) -> dict | None:
        return self._decode_obs(self._one("""SELECT * FROM observation WHERE env_key=? AND experiment_id=?
                                             ORDER BY id DESC LIMIT 1""", (env_key, experiment_id)))

    def observation(self, observation_id: int) -> dict | None:
        return self._decode_obs(self._one("SELECT * FROM observation WHERE id=?", (observation_id,)))

    def observations(self, env_key: str, experiment_id: int) -> list[dict]:
        rows = self._all("SELECT * FROM observation WHERE env_key=? AND experiment_id=? ORDER BY id",
                         (env_key, experiment_id))
        return [self._decode_obs(r) for r in rows]

    @staticmethod
    def _decode_obs(row: dict | None) -> dict | None:
        if row is None:
            return None
        row["results"] = json.loads(row.pop("results_json"))
        row["exposures"] = json.loads(row.pop("exposures_json"))
        return row

    # proposals

    def add_proposal(self, env_key: str, experiment_id: int, observation_id: int, decision: dict,
                     planned_calls: list[dict], policy_hash: str) -> int:
        return self._run("""INSERT INTO proposal (env_key, experiment_id, observation_id, verdict, recommendation, winner_key,
                            decision_json, planned_calls_json, policy_hash, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (env_key, experiment_id, observation_id, decision["verdict"], decision["recommendation"],
                          decision.get("winner_key"), json.dumps(decision), json.dumps(planned_calls), policy_hash,
                          times.iso(times.now())))

    def proposal(self, proposal_id: int) -> dict | None:
        return self._decode_proposal(self._one("SELECT * FROM proposal WHERE id=?", (proposal_id,)))

    def open_proposal(self, env_key: str, experiment_id: int) -> dict | None:
        return self._decode_proposal(self._one("SELECT * FROM proposal WHERE env_key=? AND experiment_id=? AND status='open'",
                                               (env_key, experiment_id)))

    def latest_proposal(self, env_key: str, experiment_id: int) -> dict | None:
        return self._decode_proposal(self._one("""SELECT * FROM proposal WHERE env_key=? AND experiment_id=?
                                                  ORDER BY id DESC LIMIT 1""", (env_key, experiment_id)))

    def proposals_with_status(self, *statuses: str) -> list[dict]:
        marks = ",".join("?" * len(statuses))
        return [self._decode_proposal(r) for r in self._all(f"SELECT * FROM proposal WHERE status IN ({marks})", statuses)]

    def set_proposal_status(self, proposal_id: int, status: str, expect: tuple[str, ...] | None = None) -> bool:
        """Compare-and-set, so two clicks on Approve cannot both start an execution."""
        if expect:
            marks = ",".join("?" * len(expect))
            with self.lock:
                cur = self.db.execute(f"UPDATE proposal SET status=? WHERE id=? AND status IN ({marks})",
                                      (status, proposal_id, *expect))
                return cur.rowcount == 1
        self._run("UPDATE proposal SET status=? WHERE id=?", (status, proposal_id))
        return True

    @staticmethod
    def _decode_proposal(row: dict | None) -> dict | None:
        if row is None:
            return None
        row["decision"] = json.loads(row.pop("decision_json"))
        row["planned_calls"] = json.loads(row.pop("planned_calls_json"))
        return row

    # decision log

    def log(self, kind: str, payload: dict | None = None, *, actor: str = "gavel", proposal_id: int | None = None,
            env_key: str | None = None, experiment_id: int | None = None) -> int:
        return self._run("""INSERT INTO decision_log (at, env_key, experiment_id, actor, kind, proposal_id, payload_json)
                            VALUES (?, ?, ?, ?, ?, ?, ?)""",
                         (times.iso(times.now()), env_key, experiment_id, actor, kind, proposal_id,
                          json.dumps(payload or {})))

    def log_rows(self, env_key: str | None = None, after_seq: int = 0, proposal_id: int | None = None) -> list[dict]:
        sql, args = "SELECT * FROM decision_log WHERE seq > ?", [after_seq]
        if env_key is not None:
            sql += " AND (env_key = ? OR env_key IS NULL)"
            args.append(env_key)
        if proposal_id is not None:
            sql += " AND proposal_id = ?"
            args.append(proposal_id)
        rows = self._all(sql + " ORDER BY seq", args)
        for r in rows:
            r["payload"] = json.loads(r.pop("payload_json"))
        return rows

    def last_verdict_log(self, env_key: str, experiment_id: int) -> dict | None:
        """The last refusal or raised proposal, so a refusal is logged once when it first appears, not every tick."""
        row = self._one("""SELECT * FROM decision_log WHERE env_key=?
                           AND ((experiment_id=? AND kind IN ('refusal', 'proposal_raised'))
                                OR (experiment_id IS NULL AND kind = 'policy_applied'))
                           ORDER BY seq DESC LIMIT 1""",
                        (env_key, experiment_id))
        if row:
            row["payload"] = json.loads(row.pop("payload_json"))
        return row

    # GitHub issues that mirror proposals

    def add_github_issue(self, proposal_id: int, repo: str, number: int, url: str) -> None:
        self._run("INSERT OR IGNORE INTO github_issue (proposal_id, repo, number, url) VALUES (?, ?, ?, ?)",
                  (proposal_id, repo, number, url))

    def github_issue(self, proposal_id: int) -> dict | None:
        return self._one("SELECT * FROM github_issue WHERE proposal_id=?", (proposal_id,))

    def open_github_issues(self) -> list[dict]:
        return self._all("SELECT * FROM github_issue WHERE closed=0 ORDER BY proposal_id")

    def update_github_issue(self, proposal_id: int, **fields) -> None:
        allowed = {"last_comment_id", "reported_status", "closed"}
        sets = [f"{k}=?" for k in fields if k in allowed]
        self._run(f"UPDATE github_issue SET {', '.join(sets)} WHERE proposal_id=?",
                  (*(fields[k] for k in fields if k in allowed), proposal_id))
