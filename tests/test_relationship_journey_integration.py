"""Real ordinary life, actual authorized state transitions and independent goal."""
from pathlib import Path
import sys
import json
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'integrations/sites/native/source'),str(ROOT/'integrations/chatgpt'),str(ROOT/'src')]
import headless_api as api
import engine_case
from continuity import Session
from aetherweave.simulation.relationship_journey import validate_committed_world
TARGET='peer_2008_0'

@pytest.fixture(scope='module')
def adult():
    token=api.current.set(Session())
    try:
        card=api.start_life(1)
        for _ in range(13):card=api.play_one_year(card['revision'],'drift')
        assert card['year']==2013 and card['age']==18
        return api.current.get().payloads()[0]
    finally:api.current.reset(token)

def invite(adult):
    api.current.set(Session.model_validate_json(adult));c=api.show_life_card()
    raw=api.current.get().payloads()
    refuse=api.preview_relationship_journey(TARGET,'invite_date');assert refuse['response']=='refuse'
    with pytest.raises(ValueError):api.relationship_journey_decide(c['revision'],TARGET,'invite_date',refuse['offer_digest'])
    assert api.current.get().payloads()==raw
    c=api.relationship_interact(c['revision'],TARGET,'appreciate',None)
    snap=api.current.get().payloads()
    p=api.preview_relationship_journey(TARGET,'invite_date');assert p['response']=='accept'
    assert api.current.get().payloads()==snap
    with pytest.raises(ValueError):api.relationship_journey_decide(c['revision'],TARGET,'invite_date','0'*64)
    assert api.current.get().payloads()==snap
    c=api.relationship_journey_decide(c['revision'],TARGET,'invite_date',p['offer_digest'])
    assert c['year']==2013 and api.relationship_journey_status()['stage']=='dating'
    old=Session.model_validate_json(snap[0]).world
    new=api.current.get().world
    assert old.model_dump(exclude={'relationship_journey','graph','event_log'})==new.model_dump(exclude={'relationship_journey','graph','event_log'})
    validate_committed_world(new)
    return c

def develop(c):
    c=api.play_one_year(c['revision'],'drift');assert c['year']==2014
    assert api.relationship_journey_status()['stage']=='dating'
    c=api.relationship_interact(c['revision'],TARGET,'make_promise',None)
    c=api.play_one_year(c['revision'],'drift')
    args = (TARGET, ["walk"], "social", 0)
    q = api.preview_living_moment(*args)
    assert q["response"] == "accept"
    c = api.living_moment_decide(c["revision"], *args, q["offer_digest"])
    k=next(q for q in api.relationship_scene(TARGET)['choices'] if q['id']=='keep_promise')
    c=api.relationship_interact(c['revision'],TARGET,'keep_promise',k['evidence'])
    p=api.preview_relationship_journey(TARGET,'commit_relationship');assert p['response']=='accept'
    c=api.relationship_journey_decide(c['revision'],TARGET,'commit_relationship',p['offer_digest'])
    assert c['year']==2015 and api.relationship_journey_status()['stage']=='committed'
    return c

def test_actual_two_year_journey_and_independent_shared_goal(adult):
    token=api.current.set(Session())
    try:
        c=invite(adult);saved=api.current.get().payloads()[0]
        c=develop(c);final=api.current.get().payloads()
        api.current.set(Session.model_validate_json(saved));c=develop(api.show_life_card());assert api.current.get().payloads()==final
        q=api.preview_shared_ambition(TARGET,500000,300000,100000,0,2016,2018);assert q['response']=='accept'
        before=api.current.get().world.model_copy(deep=True)
        c=api.shared_ambition_propose(c['revision'],TARGET,500000,300000,100000,0,2016,2018,q['offer_digest'])
        assert api.relationship_journey_status()['stage']=='committed' and api.shared_ambition_status()['stage']=='active'
        assert before.relationship_journey==api.current.get().world.relationship_journey
        c=api.play_planned_year(c['revision'],'financial_focus')
        assert api.relationship_journey_status()['stage']=='committed'
        assert len(api.shared_ambition_status()['goal']['measurements'])==1
        e=api.preview_relationship_journey(TARGET,'withdraw');j=api.shared_ambition_status()['goal']
        oldyear=c['year'];c=api.relationship_journey_decide(c['revision'],TARGET,'withdraw',e['offer_digest'])
        assert c['year']==oldyear and api.relationship_journey_status()['stage']=='withdrawn'
        assert api.shared_ambition_status()['goal']==j
    finally:api.current.reset(token)

@pytest.mark.parametrize('defect',['orphan','actor','marker','prior-marriage'])
def test_portable_admission_rejects_manipulated_journey(adult,defect):
    token=api.current.set(Session())
    try:
        c=invite(adult);c=develop(c);e=api.preview_relationship_journey(TARGET,'withdraw')
        c=api.relationship_journey_decide(c['revision'],TARGET,'withdraw',e['offer_digest'])
        a,p=api.current.get().payloads();active=json.loads(a);w=active['world'];j=w['relationship_journey']
        if defect=='orphan':del w['relationship_journey']
        elif defect=='actor':w['event_log'][j['steps'][0]['event_index']]['actor_id']=j['protagonist_id']
        else:
            edge=next(v for v in w['graph']['edges'].values() if v['from_id']==j['protagonist_id'] and v['to_id']==TARGET)
            if defect=='marker':edge['history']=[h for h in edge['history'] if not h.get('kind','').startswith('journey_')]
            else:edge['history'].insert(0,{'kind':'marriage','year':2012,'delta_aff':0.,'delta_trust':0.,'summary':'forged'})
        cp=json.dumps({'active':json.dumps(active),'paused':p})
        with pytest.raises(ValueError):engine_case.validate_portable(cp,c['revision'])
    finally:api.current.reset(token)


def test_actual_local_store_refuses_coherent_terminal_rollback(adult,tmp_path,monkeypatch):
    from aetherweave.persistence import store
    from aetherweave import authority
    from aetherweave.simulation.relationship_journey import ORIGIN
    token=api.current.set(Session())
    monkeypatch.setattr(store,'get_data_dir',lambda:tmp_path)
    try:
        c=invite(adult);c=develop(c);e=api.preview_relationship_journey(TARGET,'withdraw')
        c=api.relationship_journey_decide(c['revision'],TARGET,'withdraw',e['offer_digest'])
        world=api.current.get().world
        # Save actual synthetic committed snapshot, with native seal when qualified.
        authority.seal(world)
        path=store.save_world(world,'synthetic')
        original=path.read_bytes();w=store.load_world('synthetic')
        w.relationship_journey=None
        w.event_log=[event for event in w.event_log if event.origin!=ORIGIN]
        for edge in w.graph.edges.values():
            edge.history=[h for h in edge.history if not str(h.get('kind','')).startswith('journey_')]
        validate_committed_world(w)
        # Deliberate hostile in-memory fixture; prove structural sink rejects
        # even when a test force-seals this manipulated candidate in native profile.
        authority.seal(w)
        with pytest.raises(store.SaveError):store.save_world(w,'synthetic')
        assert path.read_bytes()==original
        restored=store.load_world('synthetic')
        assert restored.relationship_journey.status=='withdrawn'
        store.save_world(restored,'synthetic');assert path.read_bytes()==original
    finally:api.current.reset(token)


def test_real_long_horizon_retains_consent_and_closes_on_death(adult):
    token=api.current.set(Session())
    try:
        c=develop(invite(adult))
        first=api.current.get().world.relationship_journey.model_dump()
        for _ in range(95):
            if c['stage']!='playing':break
            c=api.play_one_year(c['revision'],'drift')
            w=api.current.get().world;validate_committed_world(w)
            assert w.relationship_journey.model_dump()['steps'][:len(first['steps'])]==first['steps']
            a,p=api.current.get().payloads()
            api.current.set(Session.model_validate_json(a))
            assert api.current.get().payloads()==(a,p)
        assert c['year']==2040 and c['stage']=='ended'
        s=api.relationship_journey_status();assert s['stage']=='impossible' and s['choices']==[]
    finally:api.current.reset(token)


def test_actual_local_store_rejects_coherent_shared_goal_rollback(adult,tmp_path,monkeypatch):
    from aetherweave.persistence import store
    from aetherweave import authority
    from aetherweave.simulation import shared_ambitions as goal
    token=api.current.set(Session())
    monkeypatch.setattr(store,'get_data_dir',lambda:tmp_path)
    try:
        c=develop(invite(adult))
        q=api.preview_shared_ambition(TARGET,500000,300000,100000,0,2016,2018)
        c=api.shared_ambition_propose(c['revision'],TARGET,500000,300000,100000,0,2016,2018,q['offer_digest'])
        t=api.shared_ambition_status()['terms_digest'];c=api.shared_ambition_decide(c['revision'],'withdraw',t)
        w=api.current.get().world;authority.seal(w)
        path=store.save_world(w,'synthetic-goal');raw=path.read_bytes()
        w=store.load_world('synthetic-goal');w.shared_ambition=None
        # Goal events occur after journey evidence, so their coherent deletion
        # leaves the journey intact and the snapshot structurally admissible.
        w.event_log=[e for e in w.event_log if e.origin!=goal.ORIGIN];goal.validate_committed_world(w);validate_committed_world(w)
        authority.seal(w)
        with pytest.raises(store.SaveError):store.save_world(w,'synthetic-goal')
        assert path.read_bytes()==raw
    finally:api.current.reset(token)
