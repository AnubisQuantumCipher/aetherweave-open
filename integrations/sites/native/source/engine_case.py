from history_pages import unpack, pack, rebase, PREFIX
import json,hashlib,sys,math
from pydantic import validate_call
from continuity import Session, Paused
from decisions import DecisionRefused
import headless_api as api
ACTIONS={'start_life','play_one_year','new_life','resume_life','continue_as_heir','choose_legacy','answer_family_offer','relationship_interact','play_planned_year','ambient_transition','shared_ambition_propose','shared_ambition_decide','relationship_journey_decide','npc_agency_enable','living_moment_decide','life_action_decide'}
def apply(job, *, report_refusal=False):
    if type(job) is not dict or set(job)!={'job_id','action','args','base_revision','checkpoint','checkpoint_sha256'} or type(job['args']) is not dict or job['action'] not in ACTIONS or type(job['base_revision']) is not int or not 0 <= job['base_revision'] <= 999: raise ValueError('invalid job')
    old=None; cp=job['checkpoint']
    if cp is not None:
        if hashlib.sha256(cp.encode()).hexdigest()!=job['checkpoint_sha256']: raise ValueError('invalid checkpoint')
        old=json.loads(unpack(cp))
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
        before=api.show_life_card(); fn=validate_call(getattr(api,job['action']),config={'strict':True})
        try:
            card=fn(**job['args'])
        except DecisionRefused:
            # Only an explicit domain rejection while staging this detached
            # request can release the reservation. No database write occurred.
            if report_refusal:
                return {"refused":True}
            raise
        if card['revision']!=job['base_revision']+1: raise ValueError('revision mismatch')
        if job['action'] in {'play_one_year','play_planned_year'} and card['year']!=before['year']+1: raise ValueError('year mismatch')
        if job['action'] in {'relationship_interact','ambient_transition','shared_ambition_propose','shared_ambition_decide','relationship_journey_decide','npc_agency_enable','living_moment_decide','life_action_decide'} and card['year']!=before['year']: raise ValueError('non-year action advanced time')
        current=api.current.get(); a,p=current.payloads()
        if current.revision != card["revision"] or current.world.current_year != card["year"]:
            raise ValueError("Serialized session and card disagree")
        # Ordinary active-world decisions must not rewrite paused bytes (including
        # older fields normalized by Pydantic on read). Only switching changes archive.
        if old is not None and job['action'] not in {'new_life','resume_life'}:p=old['paused']
        elif not current.paused:p=None
        raw=json.dumps({'active':a,'paused':p},ensure_ascii=False,separators=(',',':'))
        if len(raw.encode())>900000 or (cp and cp.startswith(PREFIX)):
            raw=pack(raw)
            validate_portable(raw,current.revision)
        return {'card':card,'checkpoint':raw}
    finally: api.current.reset(token)
# Portable saves are player-owned fictional state, not signed evidence of gameplay.
# Validate untrusted input before constructing any engine objects. Cap total bytes,
# JSON depth/nodes, and archive size; reject duplicate keys and nonfinite numbers.
def _portable_json(raw):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result: raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    def constant(value):
        raise ValueError('nonfinite JSON')
    node=json.loads(raw,object_pairs_hook=pairs,parse_constant=constant)
    stack=[(node,0)]; count=0
    while stack:
        value,depth=stack.pop(); count+=1
        if count>300000 or depth>48: raise ValueError('save JSON limit')
        if type(value) is float and not math.isfinite(value): raise ValueError('nonfinite JSON')
        if type(value) is dict: stack.extend((v,depth+1) for v in value.values())
        elif type(value) is list: stack.extend((v,depth+1) for v in value)
    return node

def validate_portable(checkpoint, revision):
    if type(checkpoint) is not str or len(checkpoint.encode())>1100000 or type(revision) is not int or not 1<=revision<=1000:
        raise ValueError('invalid portable save size or revision')
    old=_portable_json(unpack(checkpoint))
    if type(old) is not dict or set(old)!={'active','paused'} or type(old['active']) is not str or (old['paused'] is not None and type(old['paused']) is not str):
        raise ValueError('invalid checkpoint envelope')
    active=_portable_json(old['active'])
    if type(active) is not dict or set(active) not in ({'world','revision','story','legacy','favor'}, {'world','revision','story','legacy','favor','ambient'}) or type(active['revision']) is not int or active['revision']!=revision:
        raise ValueError('invalid active life')
    # Session validates world and all nested engine types; use JSON mode to
    # preserve JSON-specific conversions for archived integer keys.
    state=Session.model_validate_json(old['active'],strict=True)
    if old['paused'] is not None:
        archive=_portable_json(old['paused'])
        if type(archive) is not dict or set(archive)!={'lives'} or type(archive['lives']) is not dict:
            raise ValueError('invalid archive')
        for key,life in archive['lives'].items():
            if not key.isascii() or not key.isdecimal() or len(key)>4 or str(int(key))!=key or type(life) is not dict or set(life) not in ({'world','revision','story','legacy','favor'}, {'world','revision','story','legacy','favor','ambient'}) or type(life['revision']) is not int or life['revision']!=int(key):
                raise ValueError('invalid paused revision')
        state.paused=Paused.model_validate_json(old['paused'],strict=True).lives
    if state.revision!=revision or state.world is None or not all(1<=k==v.revision<revision and v.world is not None for k,v in state.paused.items()):
        raise ValueError('invalid saved lives')
    def world_check(world):
        if world.schema_version not in (1,2) or not 0<=world.seed<=999999 or not 1800<=world.current_year<=5000:
            raise ValueError('unsupported fictional world')
        if world.protagonist_id not in world.characters:
            raise ValueError('missing protagonist')
        if any(key!=character.id for key,character in world.characters.items()):
            raise ValueError('character identity mismatch')
        person=world.protagonist()
        age=(world.current_year if person.death_year is None else person.death_year)-person.birth_year
        if not 0<=age<=200:
            raise ValueError('invalid protagonist age')
    seeds=set()
    for life in [state,*state.paused.values()]:
        world_check(life.world)
        if life.ambient is not None and life.ambient.seed != life.world.seed:
            raise ValueError("ambient world mismatch")
        if life.world.seed in seeds:
            raise ValueError('duplicate world seed')
        seeds.add(life.world.seed)
    from decisions import validate_lives
    validate_lives(state)
    from aetherweave import authority
    for life in [state, *state.paused.values()]:
        authority.local(life.world.current_year, annual=False)
    token=api.current.set(state)
    try:
        return api.show_life_card()
    finally:
        api.current.reset(token)

def inspect(checkpoint, target=None, topic="", operation="contacts", after=-1, args=None):
    if operation in {"chronicle_summary","voice_plan","inspect_contact","life_recap","life_journal","ambient_status","shared_ambition_status","preview_shared_ambition","relationship_journey_status","preview_relationship_journey","recorded_event_evidence","npc_agency_status","living_moment_status","preview_living_moment","life_action_catalog","preview_life_action","travel_preferences"}:
        if checkpoint is None:
            if operation == "chronicle_summary":
                return api.journal.chronicle(None, 0, (args or {}).get("view", "life"))
            if operation in {"inspect_contact","preview_relationship_journey","recorded_event_evidence","preview_living_moment","preview_life_action","travel_preferences"}: raise ValueError("Start a life first")
            return {"stage":"start","revision":0,"events":[],"choices":[]}
        old=json.loads(unpack(checkpoint))
        state=Session.model_validate_json(old["active"])
        token=api.current.set(state)
        try:
            fn=validate_call(getattr(api,operation),config={"strict":True})
            return fn(**(args or {}))
        except DecisionRefused as exc:
            return {"error":str(exc)[:500],"read_only":True,"status":"refused"}
        except ValueError:
            return {"error":"Read refused. Refresh your committed life and choose a current offered action. No decision was queued by this read."}
        finally: api.current.reset(token)
    if checkpoint is None:
        return ({"stage":"start","revision":0,"choices":[]} if operation=="plan" else {"revision":0,"nodes":[],"edges":[]} if operation=="family" else {"revision":0,"cursor":-1,"events":[],"has_more":False} if operation=="updates" else {"revision":0,"contacts":[]} if target is None else {"error":"Start a life first"})
    old=json.loads(unpack(checkpoint))
    state=Session.model_validate_json(old["active"])
    if old["paused"] is not None:
        state.paused=Paused.model_validate_json(old["paused"]).lives
    token=api.current.set(state)
    try:
        if operation=="plan": return api.year_plan()
        if operation=="family": return api.family_tree()
        if operation=="updates": return api.world_updates(after)
        return api.relationship_contacts() if target is None else api.relationship_scene(target,topic)
    except (DecisionRefused, ValueError):
        return {"error":"Read refused. Refresh your committed life and choose a current offered action. No decision was queued by this read."}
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
