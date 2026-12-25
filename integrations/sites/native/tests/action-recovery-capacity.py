"""Build a disposable revision-cap fixture from the checked-in historical save."""
import hashlib
import json
from pathlib import Path
from engine_case import validate_portable

fixture = json.loads(Path(__file__).with_name("legacy-v0.7.0-checkpoint.json").read_text())
envelope = json.loads(fixture["checkpoint"])
active = json.loads(envelope["active"])
active["revision"] = 1000
envelope["active"] = json.dumps(active)
checkpoint = json.dumps(envelope)
card = validate_portable(checkpoint, 1000)
assert card["revision"] == 1000
print(json.dumps({"card": card, "checkpoint": checkpoint, "sha": hashlib.sha256(checkpoint.encode()).hexdigest()}))
