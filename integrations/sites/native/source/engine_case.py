import json,hashlib,sys
from pydantic import validate_call
from continuity import Session, Paused
import headless_api as api
ACTIONS={'start_life','play_one_year','new_life','resume_life','continue_as_heir','choose_legacy','answer_family_offer','relationship_interact'}
def apply(job):
    if type(job) is not dict or set(job)!={'job_id','action','args','base_revision','checkpoint','checkpoint_sha256'} or type(job['args']) is not dict or job['action'] not in ACTIONS or type(job['base_revision']) is not int or not 0 <= job['base_revision'] <= 999: raise ValueError('invalid job')
    old=None; cp=job['checkpoint']
    if cp is not None:
        if hashlib.sha256(cp.encode()).hexdigest()!=job['checkpoint_sha256']: raise ValueError('invalid checkpoint')
        old=json.loads(cp)
        if type(old) is not dict or set(old)!={'active','paused'} or type(old['active']) is not str or (old['paused'] is not None and type(old['paused']) is not str): raise ValueError('invalid checkpoint envelope')
        state=Session.model_validate_json(old['active'])
        if old['paused'] is not None: state.paused=Paused.model_validate_json(old['paused']).lives
        if not all(k==v.revision and k<state.revision and v.world is not None for k,v in state.paused.items()): raise ValueError('invalid paused state')
        if state.revision!=job['base_revision']: raise ValueError('stale checkpoint')
    else:
        if job['base_revision']!=0 or job['action']!='start_life': raise ValueError('invalid empty checkpoint')
        state=Session()
    token=api.current.set(state)
    try:
        before=api.show_life_card(); fn=validate_call(getattr(api,job['action']),config={'strict':True}); card=fn(**job['args'])
        if card['revision']!=job['base_revision']+1: raise ValueError('revision mismatch')
        if job['action']=='play_one_year' and card['year']!=before['year']+1: raise ValueError('year mismatch')
        if job['action']=='relationship_interact' and card['year']!=before['year']: raise ValueError('relationship action advanced time')
        current=api.current.get(); a,p=current.payloads()
        if not current.paused:p=old['paused'] if old else None
        return {'card':card,'checkpoint':json.dumps({'active':a,'paused':p},ensure_ascii=False,separators=(',',':'))}
    finally: api.current.reset(token)
def inspect(checkpoint, target=None, topic="", operation="contacts", after=-1):
    if checkpoint is None:
        return ({"revision":0,"nodes":[],"edges":[]} if operation=="family" else {"revision":0,"cursor":-1,"events":[],"has_more":False} if operation=="updates" else {"revision":0,"contacts":[]} if target is None else {"error":"Start a life first"})
    old=json.loads(checkpoint)
    state=Session.model_validate_json(old["active"])
    if old["paused"] is not None:
        state.paused=Paused.model_validate_json(old["paused"]).lives
    token=api.current.set(state)
    try:
        if operation=="family": return api.family_tree()
        if operation=="updates": return api.world_updates(after)
        return api.relationship_contacts() if target is None else api.relationship_scene(target,topic)
    finally:
        api.current.reset(token)
def cases():
    cp=None;rev=0;last=None;results=[]
    for i in range(16):
        if i==0: action,args='start_life',{'seed':57021}
        elif i==8: action,args='new_life',{'seed':57022,'revision':rev}
        elif i==11: action,args='resume_life',{'slot':8,'revision':rev}
        else: action,args='play_one_year',{'revision':rev,'choice_id':last['choices'][0]['id']}
        j={'job_id':f'synthetic-{i}','action':action,'args':args,'base_revision':rev,'checkpoint':cp,'checkpoint_sha256':hashlib.sha256(cp.encode()).hexdigest() if cp else None}
        r=apply(j);results.append(r);cp=r['checkpoint'];last=r['card'];rev=last['revision']
    return results
if __name__=='__main__':print(json.dumps(cases(),ensure_ascii=False,separators=(',',':')))
