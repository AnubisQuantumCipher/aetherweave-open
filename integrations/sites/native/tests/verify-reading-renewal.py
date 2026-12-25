"""Check every decoded world field and reading record after synthetic renewal."""
import json
import sys
from pathlib import Path
from history_pages import unpack

def world(cp):
    return json.loads(json.loads(unpack(cp))["active"])["world"]

before = world(json.loads(Path(sys.argv[1]).read_text())["checkpoint"])
after = world(Path(sys.argv[2]).read_text())
assert len(before["reading_hours_v1"]) == 64 and before == after
print("64 reading records and complete decoded world match")
