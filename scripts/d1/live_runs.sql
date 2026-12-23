-- The hosted live runs (docs/deployment/PUBLIC_API.md). One row a run: each update replaces it.
-- experiment and detail are JSON as python -m minilab.live.publish sends it; times are seconds.
CREATE TABLE IF NOT EXISTS live_runs (
  id TEXT PRIMARY KEY,
  created_at REAL NOT NULL,
  received_at REAL NOT NULL,
  experiment TEXT NOT NULL,
  detail TEXT NOT NULL
) WITHOUT ROWID;
