"""Replay frozen annual traces, capture first sealed case of each specified category."""
import json,hashlib
from pathlib import Path
from unittest.mock import patch
import engine_case as e, lifetime, postings
import headless_api as api
from continuity import Session
CASES={(571007,28):'transfer',(571001,2):'no_budget',(571001,21):'prepaid_rent',(571001,19):'education',(571001,44):'death',(571007,34):'incarceration',(571002,42):'growth',(571002,51):'coping'}
captured={}
def h(s):return hashlib.sha256(s.encode()).hexdigest()
orig=e.apply
def wrap(job,*a,**kw):
 result=orig(job,*a,**kw)
 if job['job_id'].startswith('lifetime-'):
  seed,rev=map(int,job['job_id'].split('-')[1:])
  if (seed,rev) in CASES:
   name=CASES[seed,rev]
   cp=job['checkpoint'];assert cp and job['checkpoint_sha256']==h(cp)
   case={'name':name,'prior':{'card':e.validate_portable(cp,job['base_revision']),'checkpoint':cp,'sha':h(cp)},'args':job['args'],'action':job['action'],'expected':{'card':result['card'],'checkpoint':result['checkpoint'],'sha':h(result['checkpoint'])}}
   assert captured.setdefault(name,case)==case
 return result
with patch.object(e.api,'execute',postings.audit),patch.object(e,'apply',wrap):
 for seed in range(571001,571013):
  lifetime.emit(seed=seed,stop=lifetime.run(seed))
assert set(captured)==set(CASES.values())
token=api.current.set(Session())
try:
 api.start_life(42)
 f=api.current.get().world.protagonist().finances
 for account,amount in [('real_estate_value',300000),('depreciating_assets',100000),('debt_principal',12000),('liquid_savings',10100000)]:f.set_cents(account,amount)
 a,p=api.current.get().payloads();cp=json.dumps({'active':a,'paused':p},ensure_ascii=False,separators=(',',':'))
 job=dict(job_id='synthetic-assets',action='play_one_year',base_revision=1,checkpoint=cp,checkpoint_sha256=h(cp),args=dict(revision=1,choice_id='drift'))
 result=orig(job);captured['assets']={'name':'assets','prior':{'card':e.validate_portable(cp,1),'checkpoint':cp,'sha':h(cp)},'args':job['args'],'action':job['action'],'expected':{'card':result['card'],'checkpoint':result['checkpoint'],'sha':h(result['checkpoint'])}}
finally:api.current.reset(token)
Path('movement-fixtures.json').write_text(json.dumps(captured,ensure_ascii=False,separators=(',',':')))
