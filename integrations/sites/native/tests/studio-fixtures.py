"""Build only synthetic age-18 disposable fixture worlds for studio-hosted-check."""
import hashlib
import json
import headless_api as api
from continuity import Session
from engine_case import validate_portable
out={}
for key,cash in [('short',3039999),('exact',3040000)]:
    token=api.current.set(Session())
    try:
        api.start_life(1)
        for rev in range(1,14):
            api.play_one_year(rev,'drift')
        # Fixture funding only; all subsequent spend is via actual engine actions.
        api.current.get().world.protagonist().finances.set_cents('liquid_savings',cash)
        state=api.current.get()
        active,paused=state.payloads()
        cp=json.dumps({'active':active,'paused':None},ensure_ascii=False,separators=(',',':'))
        validate_portable(cp,state.revision)
        out[key]={'format':'aetherweave-save','version':1,'revision':state.revision,
                  'checkpoint':cp,'checkpoint_sha256':hashlib.sha256(cp.encode()).hexdigest()}
    finally:
        api.current.reset(token)
print(json.dumps(out))
