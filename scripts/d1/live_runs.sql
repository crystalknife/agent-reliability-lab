-- The hosted live runs (docs/deployment/PUBLIC_API.md). One row a run: each update replaces it.
-- experiment and detail are JSON as python -m minilab.live.publish sends it; times are seconds.
CREATE TABLE IF NOT EXISTS live_runs (
  id TEXT PRIMARY KEY,
  created_at REAL NOT NULL,
  received_at REAL NOT NULL,
  experiment TEXT NOT NULL,
  detail TEXT NOT NULL
);
-- the list reads the newest 50 only: without this, each look at the page counts every row against the free daily limit
CREATE INDEX IF NOT EXISTS live_runs_newest ON live_runs (created_at);
