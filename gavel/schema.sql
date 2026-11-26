-- GAVEL SQLite schema. Keep in sync with plan/05-data-model.md.
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS observation (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  env_key         TEXT NOT NULL,
  experiment_id   INTEGER NOT NULL,
  observed_at     TEXT NOT NULL,             -- ISO 8601 UTC, when GAVEL read it
  results_json    TEXT NOT NULL,             -- verbatim get_experiment_results response
  exposures_json  TEXT NOT NULL,             -- verbatim get_experiment_exposures response
  results_as_of   TEXT,                      -- copied from results.as_of
  is_final        INTEGER NOT NULL DEFAULT 0 CHECK (is_final IN (0, 1))
);
CREATE INDEX IF NOT EXISTS observation_by_exp ON observation (env_key, experiment_id, observed_at);

CREATE TABLE IF NOT EXISTS proposal (
  id                  INTEGER PRIMARY KEY AUTOINCREMENT,
  env_key             TEXT NOT NULL,
  experiment_id       INTEGER NOT NULL,
  observation_id      INTEGER NOT NULL REFERENCES observation (id),
  verdict             TEXT NOT NULL CHECK (verdict IN ('winning', 'losing', 'inconclusive', 'insufficient_data', 'invalid')),
  recommendation      TEXT NOT NULL CHECK (recommendation IN ('ship', 'rollback', 'stop_inconclusive')),
  winner_key          TEXT,
  decision_json       TEXT NOT NULL,
  planned_calls_json  TEXT NOT NULL,
  policy_hash         TEXT NOT NULL,
  status              TEXT NOT NULL DEFAULT 'open'
                      CHECK (status IN ('open', 'approved', 'rejected', 'superseded', 'executing', 'executed', 'failed')),
  created_at          TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_proposal ON proposal (env_key, experiment_id) WHERE status = 'open';

CREATE TRIGGER IF NOT EXISTS proposal_only_status_changes
BEFORE UPDATE ON proposal
WHEN NEW.id <> OLD.id OR NEW.decision_json <> OLD.decision_json OR NEW.planned_calls_json <> OLD.planned_calls_json
  OR NEW.verdict <> OLD.verdict OR NEW.recommendation <> OLD.recommendation OR NEW.observation_id <> OLD.observation_id
BEGIN
  SELECT RAISE(ABORT, 'proposal evidence is immutable');
END;

CREATE TABLE IF NOT EXISTS decision_log (
  seq            INTEGER PRIMARY KEY AUTOINCREMENT,
  at             TEXT NOT NULL,
  env_key        TEXT,
  experiment_id  INTEGER,
  actor          TEXT NOT NULL,
  kind           TEXT NOT NULL CHECK (kind IN ('proposal_raised', 'refusal', 'superseded', 'approved', 'rejected', 'intent',
                                               'applied', 'verified', 'reconciled', 'error', 'blocked', 'policy_applied',
                                               'actions_switch')),
  proposal_id    INTEGER REFERENCES proposal (id),
  payload_json   TEXT NOT NULL DEFAULT '{}'
);

CREATE TRIGGER IF NOT EXISTS decision_log_no_update
BEFORE UPDATE ON decision_log BEGIN SELECT RAISE(ABORT, 'decision_log is append-only'); END;

CREATE TRIGGER IF NOT EXISTS decision_log_no_delete
BEFORE DELETE ON decision_log BEGIN SELECT RAISE(ABORT, 'decision_log is append-only'); END;

CREATE TABLE IF NOT EXISTS refresh_ledger (
  env_key          TEXT NOT NULL,
  experiment_id    INTEGER NOT NULL,
  kind             TEXT NOT NULL CHECK (kind IN ('results', 'exposures')),
  next_allowed_at  TEXT NOT NULL,
  last_refresh_at  TEXT,                     -- when Flagsmith last accepted a refresh (202)
  last_status      INTEGER,
  PRIMARY KEY (env_key, experiment_id, kind)
);

-- The GitHub issue that mirrors a proposal, so a person can approve from where they already work.
CREATE TABLE IF NOT EXISTS github_issue (
  proposal_id      INTEGER PRIMARY KEY REFERENCES proposal (id),
  repo             TEXT NOT NULL,
  number           INTEGER NOT NULL,
  url              TEXT NOT NULL,
  last_comment_id  INTEGER NOT NULL DEFAULT 0,  -- comments up to this id have been read
  reported_status  TEXT,                        -- the proposal status last posted back to the issue
  closed           INTEGER NOT NULL DEFAULT 0 CHECK (closed IN (0, 1))
);
