CREATE TABLE imports (
  owner TEXT PRIMARY KEY,
  ticket TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL CHECK(status IN ('pending','completed')),
  checkpoint_sha256 TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
