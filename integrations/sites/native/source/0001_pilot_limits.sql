CREATE TABLE IF NOT EXISTS pilot_accounts (
  owner TEXT PRIMARY KEY,
  admitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
--> statement-breakpoint
CREATE TABLE IF NOT EXISTS pilot_rate (
  owner TEXT PRIMARY KEY,
  bucket INTEGER NOT NULL,
  requests INTEGER NOT NULL CHECK(requests >= 0 AND requests <= 360)
);
