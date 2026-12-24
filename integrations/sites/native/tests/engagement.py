"""Synthetic engagement only. The worker must decide every later step."""
import hashlib
import json

from continuity import Session
from engine_case import validate_portable
from test_marriage_authority import ready

checkpoint=json.dumps({"active":Session(world=ready(),revision=12).model_dump_json(),"paused":None},separators=(",",":"))
validate_portable(checkpoint,12)
print(json.dumps({"format":"aetherweave-save","version":1,"revision":12,"checkpoint":checkpoint,
                  "checkpoint_sha256":hashlib.sha256(checkpoint.encode()).hexdigest()}))

