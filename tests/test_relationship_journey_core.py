import pytest
from aetherweave.models.state import Character,WorldState,Event,Memory
from aetherweave.models.relationships import Relationship
from aetherweave.simulation import relationship_journey as journey
from aetherweave.simulation import living_relationships as living


def fixture():
    p=Character(id='p',name='Player',birth_year=1980,is_protagonist=True)
    n=Character(id='n',name='Contact',birth_year=1980)
    w=WorldState(seed=42,current_year=2000,protagonist_id='p',characters={'p':p,'n':n},schema_version=2)
    for a,b in [('p','n'),('n','p')]:
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=70.,affection=40.,last_interact_year=2000))
    living.interact(w,'n','appreciate')
    return w


def decide(w,action):
    p=journey.preview(w,'n',action)
    return journey.decide(w,'n',action,p['offer_digest'])


def test_read_preview_no_change_and_explicit_accept():
    w=fixture();raw=w.model_dump_json();p=journey.preview(w,'n','invite_date')
    for _ in range(100): assert journey.preview(w,'n','invite_date')==p
    assert raw==w.model_dump_json() and 'relationship_journey' not in w.model_dump()
    before=w.model_copy(deep=True);e=decide(w,'invite_date')
    assert w.relationship_journey.status=='dating' and e.actor_id=='n'
    journey.verify_journey_transition(before,w,'relationship_journey_decide')
    assert w.current_year==2000 and w.graph.get('p','n').romance==before.graph.get('p','n').romance
    assert w.graph.get('n','p').trust==before.graph.get('n','p').trust
    restored=WorldState.model_validate_json(w.model_dump_json());journey.validate_committed_world(restored)
    assert restored.model_dump_json()==w.model_dump_json()


def test_decline_terminal_no_affection_farming():
    w=fixture();w.graph.get('n','p').trust=5.;before=w.model_copy(deep=True);decide(w,'invite_date')
    assert w.relationship_journey.status=='declined'
    journey.verify_journey_transition(before,w,'relationship_journey_decide')
    assert w.graph.get('n','p').trust==5.
    raw=w.model_dump_json()
    with pytest.raises(ValueError):decide(w,'invite_date')
    assert raw==w.model_dump_json()


@pytest.mark.parametrize('defect',['minor','dead','kin','same','legacy_partner','anonymous_marriage','missing_reverse','no_memory','gift_only','historical'])
def test_ineligible_and_missing_evidence_refuse(defect):
    w=fixture();target='n'
    if defect=='minor':w.characters['n'].birth_year=1983
    elif defect=='dead':w.characters['n'].death_year=1999
    elif defect=='kin':w.graph.get('p','n').history.append({'kind':'parent_child','year':1980})
    elif defect=='same':target='p'
    elif defect=='legacy_partner':w.graph.get('p','n').history.append({'kind':'romantic_start','year':1999})
    elif defect=='anonymous_marriage':w.characters['n'].values_alignment['marriage_year']=1999.
    elif defect=='missing_reverse':w.graph.edges.pop(('n','p'))
    elif defect=='no_memory':w.characters['n'].memories=[]
    elif defect=='gift_only':
        w.event_log[0].tags=['living_relationship','gift_support'];w.characters['n'].memories[0].tags=['living_relationship','gift_support','event_index:0']
    else:w.schema_version=1
    raw=w.model_dump_json()
    if defect in ('no_memory','gift_only'):
        p=journey.preview(w,target,'invite_date');assert p['response']=='refuse'
        with pytest.raises(ValueError):journey.decide(w,target,'invite_date',p['offer_digest'])
    else:
        with pytest.raises(ValueError):journey.preview(w,target,'invite_date')
    assert raw==w.model_dump_json()


def test_stale_offer_and_no_private_financial_influence():
    w=fixture();p=journey.preview(w,'n','invite_date');w.protagonist().finances.liquid_savings=1000000.
    assert journey.preview(w,'n','invite_date')==p
    w.graph.get('n','p').trust-=1.;raw=w.model_dump_json()
    with pytest.raises(ValueError):journey.decide(w,'n','invite_date',p['offer_digest'])
    assert raw==w.model_dump_json()


def test_later_contact_commit_and_withdraw():
    w=fixture();decide(w,'invite_date')
    with pytest.raises(ValueError):journey.preview(w,'n','commit_relationship')
    w.current_year+=1;assert journey.preview(w,'n','commit_relationship')['response']=='refuse'
    living.interact(w,'n','appreciate');before=w.model_copy(deep=True);decide(w,'commit_relationship')
    assert w.relationship_journey.status=='committed'
    journey.verify_journey_transition(before,w,'relationship_journey_decide')
    before=w.model_copy(deep=True);decide(w,'withdraw');assert w.relationship_journey.status=='withdrawn'
    journey.verify_journey_transition(before,w,'relationship_journey_decide')
    with pytest.raises(ValueError):journey.verify_journey_transition(w,before,'relationship_journey_decide')


def test_commit_declined_not_force_breakup_or_repeat():
    w=fixture();decide(w,'invite_date');w.current_year+=1;living.interact(w,'n','appreciate');w.graph.get('n','p').trust=30.
    decide(w,'commit_relationship');assert w.relationship_journey.status=='dating'
    assert w.relationship_journey.steps[-1].response=='decline'
    with pytest.raises(ValueError):journey.preview(w,'n','commit_relationship')
    decide(w,'withdraw');assert w.relationship_journey.status=='withdrawn'


def test_terminal_death_and_heir_no_consent():
    w=fixture();decide(w,'invite_date');before=w.model_copy(deep=True)
    w.protagonist().death_year=w.current_year
    w.event_log.append(Event(year=w.current_year,category='health',title='Death',description='Died',involved=['p'],tags=['death'],origin='rule:engine'))
    journey.close_invalid(w,cause_id=len(w.event_log)-1);assert w.relationship_journey.status=='impossible'
    w.current_year+=1;journey.verify_journey_transition(before,w,'play_one_year')
    w.protagonist_id='n';journey.validate_world(w)
    assert journey.status(w)['choices']==[]


def test_npc_independent_ending_needs_negative_receipt():
    w=fixture();decide(w,'invite_date');w.current_year+=1
    w.graph.get('n','p').trust=5.
    assert journey.close_invalid(w) is None
    w.event_log.append(Event(year=w.current_year,category='social',title='Broken',description='Promise broken',involved=['p','n'],actor_id='p',tags=['living_relationship','broken'],origin='rule:living_relationships'))
    e=journey.close_invalid(w);assert e.actor_id=='n' and w.relationship_journey.status=='ended'


@pytest.mark.parametrize('tamper',['drop_journey','drop_marker','orphan_event','tamper_actor','tamper_reason','unrelated_writer'])
def test_structural_and_transition_tamper_refused(tamper):
    w=fixture();decide(w,'invite_date');before=w.model_copy(deep=True);step=w.relationship_journey.steps[-1]
    if tamper=='drop_journey':w.relationship_journey=None
    elif tamper=='drop_marker':w.graph.get('p','n').history.pop()
    elif tamper=='orphan_event':w.event_log.append(w.event_log[-1].model_copy())
    elif tamper=='tamper_actor':w.event_log[step.event_index].actor_id='p'
    elif tamper=='tamper_reason':w.relationship_journey=w.relationship_journey.model_copy(update={'steps':[step.model_copy(update={'reason':'different_priorities'})]})
    else:
        decide(w,'withdraw')
        with pytest.raises(ValueError):journey.verify_journey_transition(before,w,'relationship_interact')
        return
    with pytest.raises(ValueError):journey.validate_committed_world(w)


def test_ordinary_engine_generated_invitation_reachable():
    # Real headless startup and annual progression, no constructed graph.
    import sys
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(root/'integrations/sites/native/source'),str(root/'integrations/chatgpt')]
    import headless_api as api
    from continuity import Session
    token=api.current.set(Session())
    try:
        c=api.start_life(1)
        for _ in range(13):c=api.play_one_year(c['revision'],'drift')
        assert c['year']==2013 and c['age']==18
        c=api.relationship_interact(c['revision'],'peer_2008_0','appreciate',None)
        w=api.current.get().world
        p=journey.preview(w,'peer_2008_0','invite_date');assert p['response']=='accept'
        before=w.model_copy(deep=True)
        journey.decide(w,'peer_2008_0','invite_date',p['offer_digest'])
        journey.verify_journey_transition(before,w,'relationship_journey_decide')
    finally:api.current.reset(token)


def test_terminal_history_rejects_preexisting_marriage_but_allows_later_unrelated():
    w=fixture();decide(w,'invite_date');decide(w,'withdraw')
    old=w.model_copy(deep=True);old.graph.get('p','n').history.insert(0,{'year':1999,'kind':'marriage'})
    with pytest.raises(ValueError):journey.validate_committed_world(old)
    w.characters['other']=Character(id='other',name='Other',birth_year=1980)
    w.graph.upsert(Relationship(from_id='p',to_id='other',history=[{'year':2000,'kind':'marriage'}]))
    w.protagonist().values_alignment['marriage_year']=2000.
    w.event_log.append(Event(year=2000,category='family',title='Later marriage',description='Later unrelated fictional marriage',involved=['p','other'],tags=['family','marriage'],origin='agent:family'))
    journey.validate_committed_world(w)


def test_local_persistence_rejects_coherent_terminal_rollback():
    w=fixture();decide(w,'invite_date');decide(w,'withdraw');before=w.model_copy(deep=True)
    w.event_log=[e for e in w.event_log if e.origin!=journey.ORIGIN]
    for edge in w.graph.edges.values():edge.history=[h for h in edge.history if not str(h.get('kind','')).startswith('journey_')]
    w.relationship_journey=None
    journey.validate_committed_world(w)
    with pytest.raises(ValueError):journey.verify_journey_persistence(before,w)
    journey.verify_journey_persistence(before,before.model_copy(deep=True))
