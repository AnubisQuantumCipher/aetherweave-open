import json,hashlib
import headless_api as api
from continuity import Session
from engine_case import validate_portable
from test_reading_hour import pair
def capture():
 s=api.current.get();a,p=s.payloads();cp=json.dumps({'active':a,'paused':p},ensure_ascii=False,separators=(',',':'))
 return dict(card=validate_portable(cp,s.revision),checkpoint=cp,sha=hashlib.sha256(cp.encode()).hexdigest())
f={}
for seed in (420101,420102,420105):
 api.current.set(Session());api.start_life(seed)
 for rev in range(1,14):api.play_one_year(rev,'drift')
 plan=dict(kind='everyday',parameters=api.life_action_catalog()['reading_hour_v1']['parameters'])
 q=api.preview_life_action(**plan)
 f[q['reading_hour_v1']['outcome']]=dict(base=capture(),plan=plan,quote=q)
for reason in ('quiet','tired','stress'):
 w=pair()
 if reason=='quiet':w.characters['n'].traits.extraversion=-.1
 elif reason=='tired':w.characters['n'].health.vitality=39.
 else:w.characters['n'].health.stress_load=.65
 api.current.set(Session(world=w,revision=1));plan=dict(kind='everyday',parameters=api.life_action_catalog()['reading_hour_v1']['parameters']);q=api.preview_life_action(**plan)
 assert q['reading_hour_v1']['outcome']=='withdrew'
 f[reason]=dict(base=capture(),plan=plan,quote=q)
assert {'solo','declined','discussed','quiet','tired','stress'}==set(f)
print(json.dumps(f,ensure_ascii=False))
