"""Disposable inheritance cases, no actual player data."""
import copy,hashlib,json
import engine_case as e
from test_shared_playtest_controls import legacy_fixtures,api,Session,snapshot
import history_pages as pages

def h(s):return hashlib.sha256(s.encode()).hexdigest()
def rec(cp,r):return dict(card=e.validate_portable(cp,r),checkpoint=cp,sha=h(cp))
def apply(cp,r,action,**args):
 return e.apply(dict(job_id='fixture',action=action,base_revision=r,checkpoint=cp,checkpoint_sha256=h(cp),args=dict(revision=r,**args)))
def save(x):return dict(card=x['card'],checkpoint=x['checkpoint'],sha=h(x['checkpoint']))
def mod(cp, fn, paused=False):
 packet=json.loads(cp);key='paused' if paused else 'active';a=json.loads(packet[key]);scene=a['lives']['2'] if paused else a
 fn(scene);packet[key]=json.dumps(a);return json.dumps(packet)
def snapshot_fixture():
 w,kids=legacy_fixtures.LegacyTest().fixture(cash=2345.67)
 f=w.protagonist().finances;f.real_estate_value=9876.54;f.depreciating_assets=1234.56;f.debt_principal=2000.00
 for c in w.characters.values():c.finances.canonicalize();c.career.canonicalize_wage()
 token=api.current.set(Session(world=w,revision=1))
 try:
  before=snapshot()
  api.continue_as_heir(1,kids[0].id)
  result=snapshot()
  return before,result,kids[0].id,kids[1].id
 finally:api.current.reset(token)
before,current,heir,sibling=snapshot_fixture()
current_rec=rec(current,2)
scene=json.loads(json.loads(current)['active'])['legacy']
assert scene['sibling_id']==sibling and scene['heir_id']==heir
archive=apply(current,2,'new_life',seed=7)['checkpoint']
def historic(a):
 for person in a['world']['characters'].values():
  person['finances'].pop('money_cents',None)
  job=person['career'].get('current_occupation')
  if job:job.pop('income_cents',None)
 # historical pre-cents writer left parent's pre-bequest assets intact.
 parent_id=scene['parent_id'];base=json.loads(json.loads(before)['active'])['world']['characters'][parent_id]['finances']
 f=a['world']['characters'][parent_id]['finances']
 for k in ('liquid_savings','real_estate_value','depreciating_assets','debt_principal'):f[k]=base[k]
old=mod(current,historic)
old_rec=rec(old,2)
bad={}
for field,value in [('sibling_name','Wrong sibling'),('share_cents',1),('inherited_cents',99999999),('parent_id',heir),('sibling_id',heir),('memory',None),('parent_name','Wrong parent')]:
 bad[field]={'active':mod(current,lambda a:a['legacy'].__setitem__(field,value)),'archive':mod(archive,lambda a:a['legacy'].__setitem__(field,value),True)}
 for k,val in bad[field].items():
  try:e.validate_portable(val,2 if k=='active' else 3)
  except ValueError:pass
  else:raise AssertionError((field,k))
outer=json.loads(archive);a=json.loads(outer['active']);a['revision']=1000;outer['active']=pages.encode(a);raw=pages.encode(outer);packed=pages.pack(raw);renew=pages.rebase(packed);resumed=apply(renew,2,'resume_life',slot=1);settled=apply(resumed['checkpoint'],3,'choose_legacy',choice_id='share')
f={'heir':heir,'sibling':sibling,'parent':scene['parent_id'],'current':current_rec,'before':rec(before,1),'archive':rec(archive,3),'legacy_float':old_rec,'packed':rec(packed,1000),'renew':rec(renew,2),'resumed':save(resumed),'renew_share':save(settled),'bad':bad,'share_cents':scene['share_cents'],'inherited_cents':scene['inherited_cents']}
for name,cp in [('current',current),('legacy_float',old)]:
 f[name+'_keep']=save(apply(cp,2,'choose_legacy',choice_id='keep'))
 f[name+'_share']=save(apply(cp,2,'choose_legacy',choice_id='share'))
f['archive_resume']=save(apply(archive,3,'resume_life',slot=2))
print(json.dumps(f,ensure_ascii=False,separators=(',',':')))
