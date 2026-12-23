import pytest
from aetherweave.models.state import WorldState,Character,Event
from aetherweave.models.relationships import Relationship
from aetherweave.models.health import Condition
from aetherweave.simulation import npc_agency as agency


def fixture():
    p=Character(id='p',name='Player',birth_year=1980,is_protagonist=True)
    w=WorldState(seed=42,current_year=2000,protagonist_id='p',characters={'p':p},schema_version=2)
    for i in range(6):
        c=Character(id=f'n{i}',name=f'Contact{i}',birth_year=1988 if i==0 else 1980)
        if i==1:c.traits.ambition=1.
        if i==2:c.health.stress_load=.7
        if i==3:c.traits.curiosity=1.
        w.characters[c.id]=c
        for a,b in [('p',c.id),(c.id,'p')]:w.graph.upsert(Relationship(from_id=a,to_id=b,salience=float(8-i)))
    return w


def advance(w):
    before=w.model_copy(deep=True);year=w.current_year
    events=agency.advance_year(w,completed_year=year);w.current_year+=1
    agency.verify_agency_transition(before,w,'play_one_year')
    return events


def test_activate_pure_selection_bounded_legacy_absent_and_no_player_control():
    w=fixture();raw=w.model_dump_json();assert 'npc_agency' not in w.model_dump()
    for _ in range(100):assert not agency.status(w)['enabled']
    assert w.model_dump_json()==raw
    before=w.model_copy(deep=True);events=agency.activate(w);agency.verify_agency_transition(before,w,agency.ACTION)
    assert len(events)==len(w.npc_agency.tracks)==4 and w.current_year==2000
    assert [g.actor_id for g in w.npc_agency.tracks]==['n0','n1','n2','n3']
    assert [g.kind for g in w.npc_agency.tracks]==['skill','career','wellbeing','skill']
    assert w.characters==before.characters and w.graph==before.graph
    clone=before.model_copy(deep=True);agency.activate(clone);assert clone.model_dump_json()==w.model_dump_json()
    with pytest.raises(ValueError):agency.activate(w)


def test_independent_real_effects_multiple_years_restart_and_terminal_sticky():
    w=fixture();agency.activate(w);p=w.protagonist().model_dump();original_finances={k:c.finances.model_dump() for k,c in w.characters.items()}
    for _ in range(3):
        advance(w);raw=w.model_dump_json();w=WorldState.model_validate_json(raw);agency.validate_committed_world(w);assert raw==w.model_dump_json()
    assert {g.status for g in w.npc_agency.tracks}=={'achieved'}
    assert w.characters['n1'].career.human_capital==39.
    assert w.characters['n2'].health.stress_load==pytest.approx(.5)
    assert w.characters['n0'].skills and w.protagonist().model_dump()==p
    assert all(c.finances.model_dump()==original_finances[k] for k,c in w.characters.items())
    raw=w.model_dump_json();assert agency.advance_year(w,completed_year=w.current_year)==[];assert raw==w.model_dump_json()


def test_high_stress_conflict_and_blocked_action_do_not_fake_goal_progress():
    w=fixture();agency.activate(w);w.characters['n1'].health.stress_load=.8
    w.characters['n3'].health.chronic_conditions.append(Condition(name='Illness',severity=.95,onset_year=2000))
    advance(w);by={g.actor_id:g for g in w.npc_agency.tracks}
    r=by['n1'].initiatives[-1];assert r.action=='recover' and r.before_value==r.after_value and r.after_stress<r.before_stress
    r=by['n3'].initiatives[-1];assert r.action=='defer' and r.before_value==r.after_value


def test_death_and_observer_handoff_archive_no_inherited_goal():
    w=fixture();agency.activate(w);before=w.model_copy(deep=True)
    w.characters['n0'].death_year=2000;w.protagonist().death_year=2000
    agency.advance_year(w,completed_year=2000);w.current_year+=1;agency.verify_agency_transition(before,w,'play_one_year')
    assert [g.status for g in w.npc_agency.tracks]==['impossible','archived','archived','archived']
    prior=w.model_copy(deep=True);w.characters['p'].is_protagonist=False;w.characters['n1'].is_protagonist=True;w.protagonist_id='n1'
    agency.verify_agency_transition(prior,w,'continue_as_heir')
    assert agency.advance_year(w,completed_year=w.current_year)==[]


@pytest.mark.parametrize('case',['orphan','drop_record','actor','tampered_value','gap','foreign_goal','unrelated_delta'])
def test_invalid_history_and_unrelated_writer_refused(case):
    w=fixture();agency.activate(w);advance(w);old=w.model_copy(deep=True);g=w.npc_agency.tracks[0];r=g.initiatives[-1]
    if case=='orphan':w.npc_agency=None
    elif case=='drop_record':w.npc_agency=w.npc_agency.model_copy(update={'tracks':[g.model_copy(update={'initiatives':[]}),*w.npc_agency.tracks[1:]]})
    elif case=='actor':w.event_log[r.event_index].actor_id='p'
    elif case=='tampered_value':w.event_log[r.event_index].impacts['agency_after_value']+=.5
    elif case=='gap':w.current_year+=1
    elif case=='foreign_goal':w.npc_agency=w.npc_agency.model_copy(update={'tracks':[g.model_copy(update={'actor_id':'n5'}),*w.npc_agency.tracks[1:]]})
    else:
        advance(w)
        with pytest.raises(ValueError):agency.verify_agency_transition(old,w,'relationship_interact')
        return
    with pytest.raises(ValueError):agency.validate_committed_world(w)


def test_existing_ordinary_seed_reaches_real_npc_cohort():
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
        w=api.current.get().world;before=w.model_copy(deep=True)
        agency.activate(w);agency.verify_agency_transition(before,w,agency.ACTION)
        assert w.npc_agency.tracks and all(g.actor_id in before.characters for g in w.npc_agency.tracks)
    finally:api.current.reset(token)


def test_unqualified_defer_cannot_be_accepted_by_actual_annual_authority():
    w=fixture();agency.activate(w);before=w.model_copy(deep=True)
    # Produce a real defer with a severe condition, then remove only that
    # condition from the final staged world (simulated faulty yearly writer).
    w.characters['n3'].health.chronic_conditions.append(Condition(name='Illness',severity=.95,onset_year=2000))
    agency.advance_year(w,completed_year=2000);w.current_year+=1
    w.characters['n3'].health.chronic_conditions=[]
    agency.validate_committed_world(w)  # historical evidence is internally coherent
    with pytest.raises(ValueError):agency.verify_agency_transition(before,w,'play_one_year')
