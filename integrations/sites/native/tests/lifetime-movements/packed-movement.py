import json,hashlib
from pathlib import Path
import engine_case as e
import history_pages as pages

def h(x):return hashlib.sha256(x.encode()).hexdigest()
def rec(cp,r):return dict(card=e.validate_portable(cp,r),checkpoint=cp,sha=h(cp))
case=json.loads(Path('movement-fixtures.json').read_text())['transfer']
outer=json.loads(case['prior']['checkpoint']);active=json.loads(outer['active']);active['revision']=1000;outer['active']=pages.encode(active);packed=pages.pack(pages.encode(outer))
renew=pages.rebase(packed)
a=dict(case['args'],revision=1)
result=e.apply(dict(job_id='packed-annual',action=case['action'],base_revision=1,checkpoint=renew,checkpoint_sha256=h(renew),args=a))
x=result['card']['year_summary']['finances']['movements_v1'];expected=case['expected']['card']['year_summary']['finances']['movements_v1'];assert x==dict(expected,revision=2)
out=dict(packed=rec(packed,1000),renewed=rec(renew,1),expected=dict(card=result['card'],checkpoint=result['checkpoint'],sha=h(result['checkpoint'])),action=case['action'],args=a)
Path('packed-movement.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
