import hashlib,json
from test_reading_hour import pair
from continuity import Session
from engine_case import validate_portable
from aetherweave.simulation import everyday_agency as a,reading_hour as r
w=pair()
for yr in range(64):
 w.current_year=2000+yr
 q=a.preview(w,[r.step()],0)
 a.decide(w,[r.step()],0,q['offer_digest'])
w.current_year=2064
s=Session(world=w,revision=65);active,paused=s.payloads()
cp=json.dumps({'active':active,'paused':paused},ensure_ascii=False,separators=(',',':'))
print(json.dumps({'card':validate_portable(cp,s.revision),'checkpoint':cp,'sha':hashlib.sha256(cp.encode()).hexdigest()},ensure_ascii=False))
