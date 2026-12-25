"""Frozen synthetic trajectory and exact annual posting evidence."""
from pathlib import Path
import hashlib
import json
import sys

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
assert len(rows) == 1481
assert sum("rev" in r for r in rows) == 767
movements = {(r["seed"], r["posting_rev"]): r["movements"] for r in rows if "movements" in r}
assert len(movements) == 677
assert sum(len(r["entries"]) for r in movements.values()) == 1129
assert hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest() == "779a4248ce9ca35a46055b59b415aca8c5c42614040d23928807ec69f0a74be8"
print("767 exact checkpoint hashes, 677 distinct receipts, 1129 postings")
