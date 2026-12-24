"""Generate an actual natural seeded sibling offer and hostile variants; no live data."""
import hashlib
import json
from pathlib import Path
import sys
from continuity import SessionStore, callback_index
from engine_case import validate_portable

path=Path(sys.argv[1])
assert path.is_file()
store=SessionStore(str(path))
with store.session() as state:
    assert state.favor and state.favor.offered
    idx=callback_index(state.world,state.favor)
    assert idx is not None
    def payload(s):
        active,paused=s.payloads()
        checkpoint=json.dumps({"active":active,"paused":paused},ensure_ascii=False,separators=(",",":"))
        return {"checkpoint":checkpoint,"checkpoint_sha256":hashlib.sha256(checkpoint.encode()).hexdigest()}
    base=payload(state)
    card=validate_portable(base["checkpoint"],state.revision)
    variants={}
    for variant in ("missing","altered","duplicate"):
        s=state.model_copy(deep=True)
        event=s.world.event_log[idx]
        if variant=="missing": event.cause_id=None
        elif variant=="altered": event.description="A commitment that was never made."
        else: s.world.event_log.append(event.model_copy(deep=True))
        assert callback_index(s.world,s.favor) is None
        variants[variant]=payload(s)
    print(json.dumps({"card":card,"revision":state.revision,"sibling":state.favor.sibling_id,"base":base,"variants":variants},ensure_ascii=False))
