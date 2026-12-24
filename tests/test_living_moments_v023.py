"""Independent synthetic life and receipt checks. No user saves."""
import json
import pytest
from aetherweave.models.state import Character, WorldState
from aetherweave.models.relationships import Relationship
from aetherweave.models.money import verify_transition
from aetherweave.simulation import living_moments as m, relationship_journey as j, living_relationships as r

def fixture(dating=True):
    p=Character(id='p',name='Person',birth_year=1980,is_protagonist=True)
    n=Character(id='n',name='Friend',birth_year=1981)
    w=WorldState(seed=42,current_year=2000,protagonist_id='p',characters={'p':p,'n':n},schema_version=2)
    p.finances.post('liquid_savings',credit=100000)
    for a,b in [('p','n'),('n','p')]:
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=70.,affection=40.,last_interact_year=2000))
    if dating:
        r.interact(w,'n','appreciate')
        q=j.preview(w,'n','invite_date');j.decide(w,'n','invite_date',q['offer_digest'])
    return w

def test_exact_first_date_measured_and_replayable():
    w=fixture();before=w.model_copy(deep=True);args=dict(target_id='n',activities=['gym','healthy_dinner','movie'],mode='date',budget_cents=10000)
    offer=m.preview(w,**args)
    assert offer['response']=='accept' and offer['minutes']==255 and offer['quoted_cents']==8900
    assert w.model_dump_json()==before.model_dump_json()
    e=m.decide(w,**args,offer_digest=offer['offer_digest'])
    assert w.current_year==2000 and w.relationship_journey==before.relationship_journey
    assert e.tags[1]=='completed' and e.impacts['spent_cents']==8900
    assert w.protagonist().finances.cents('liquid_savings')==before.protagonist().finances.cents('liquid_savings')-8900
    assert w.characters['n'].finances==before.characters['n'].finances
    assert w.protagonist().health.stress_load<=before.protagonist().health.stress_load
    assert e.cause_id==len(w.event_log)-2 and w.event_log[e.cause_id].actor_id=='n'
    assert all(any(f'event_index:{len(w.event_log)-1}' in x.tags for x in c.memories) for c in w.characters.values())
    verify_transition(before,w);m.verify_transition(before,w,'living_moment_decide',{**args,'offer_digest':offer['offer_digest']})
    restored=WorldState.model_validate_json(w.model_dump_json());m.validate_committed_world(restored)
    assert restored.model_dump_json()==w.model_dump_json()
    assert m.status(restored)['recent'][-1]['activities']==args['activities']
    assert j._positive(w,len(w.event_log)-1,'p','n')
    raw=w.model_dump_json()
    with pytest.raises(ValueError):m.decide(w,**args,offer_digest=offer['offer_digest'])
    assert w.model_dump_json()==raw

@pytest.mark.parametrize('response',['decline','alternative'])
def test_independent_refusal_no_expense(response):
    w=fixture()
    if response=='decline':w.graph.get('n','p').trust=10.
    else:w.characters['n'].health.vitality=30.
    args=dict(target_id='n',activities=['gym','healthy_dinner'],mode='date',budget_cents=10000)
    before=w.model_copy(deep=True);offer=m.preview(w,**args);assert offer['response']==response
    e=m.decide(w,**args,offer_digest=offer['offer_digest'])
    assert e.actor_id=='n' and e.tags[1]=='response' and not e.impacts
    assert before.model_dump(exclude={'event_log'})==w.model_dump(exclude={'event_log'})
    assert len(w.event_log)==len(before.event_log)+2

@pytest.mark.parametrize('defect',['minor','kin','dead','unknown','budget','duplicate','uncanonical','nojourney','stale','too_many'])
def test_fail_closed(defect):
    w=fixture();args=dict(target_id='n',activities=['gym','healthy_dinner','movie'],mode='date',budget_cents=10000)
    offer=m.preview(w,**args)
    if defect=='minor':w.characters['n'].birth_year=1990
    elif defect=='kin':w.graph.get('p','n').history.append({'kind':'parent_child','year':1980})
    elif defect=='dead':w.characters['n'].death_year=1999
    elif defect=='unknown':args['target_id']='fake'
    elif defect=='budget':args['budget_cents']=1
    elif defect=='duplicate':args['activities']=['gym','gym']
    elif defect=='uncanonical':w=fixture();w.protagonist().finances=type(w.protagonist().finances)(liquid_savings=1000.)
    elif defect=='nojourney':w=fixture(False)
    elif defect=='stale':w.graph.get('n','p').trust-=1
    else:args['activities']=['gym','walk','park','movie']
    raw=w.model_dump_json()
    with pytest.raises(ValueError):m.decide(w,**args,offer_digest=offer['offer_digest'])
    assert w.model_dump_json()==raw

def test_limited_social_and_forged_receipts():
    w=fixture(False)
    args=dict(target_id='n',activities=['walk'],mode='social',budget_cents=0)
    for _ in range(2):
        offer=m.preview(w,**args);m.decide(w,**args,offer_digest=offer['offer_digest'])
    with pytest.raises(ValueError):m.preview(w,**args)
    for defect in ('orphan','actor','amount','agenda'):
        copy=w.model_copy(deep=True)
        if defect=='orphan':copy.event_log.pop(-2)
        elif defect=='actor':copy.event_log[-2].actor_id='p'
        elif defect=='amount':copy.event_log[-1].impacts['spent_cents']=1.
        else:copy.event_log[-1].tags[3]='movie'
        with pytest.raises(ValueError):m.validate_committed_world(copy)
