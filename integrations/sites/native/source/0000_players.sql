CREATE TABLE players (
  owner TEXT PRIMARY KEY,
  revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 1000),
  card_json TEXT NOT NULL,
  checkpoint TEXT NOT NULL,
  checkpoint_sha256 TEXT NOT NULL,
  last_job TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
--> statement-breakpoint
CREATE TABLE jobs (
  owner TEXT NOT NULL,
  job_id TEXT NOT NULL,
  base_revision INTEGER NOT NULL CHECK(base_revision BETWEEN 0 AND 999),
  action TEXT NOT NULL,
  args_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('pending','completed')),
  result_sha256 TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(owner,job_id),
  UNIQUE(owner,base_revision)
);
