"""Regression controls for independent v014 goal authority review."""
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'integrations/sites/native/source'),str(ROOT/'integrations/chatgpt'),str(ROOT/'src')]
import headless_api as api
from continuity import Session
from aetherweave.models.shared_ambition import SharedAmbition, TermRecord
from aetherweave.simulation import shared_ambitions as goal
from test_shared_ambition_integration import ordinary_adult, BASE

@pytest.fixture
def active(ordinary_adult):
    token=api.current.set(Session.model_validate_json(ordinary_adult))
    try:
        before=api.current.get().world.model_copy(deep=True)
        p=api.preview_shared_ambition(**BASE)
        api.shared_ambition_propose(api.current.get().revision,**BASE,offer_digest=p['offer_digest'])
        w=api.current.get().world
        goal.verify_goal_transition(before,w,'shared_ambition_propose')
        yield w
    finally:api.current.reset(token)

@pytest.mark.parametrize('case',['orphan','gap','drop_consent','orphan_budget','wrong_goal_identity','minor_at_consent'])
def test_structurally_inconsistent_import_refused(active,case):
    w=active.model_copy(deep=True);g=w.shared_ambition
    if case=='orphan':w.shared_ambition=None
    elif case=='gap':w.current_year+=1
    elif case=='drop_consent':
        r=g.terms_history[-1];npc=next(c for c in r.consents if c.actor_id==r.terms.participant_id)
        w.shared_ambition=SharedAmbition(status='countered',terms_history=[TermRecord(terms=r.terms,proposal_event_index=r.proposal_event_index,contact_event_index=r.contact_event_index,consents=[npc])])
    elif case=='orphan_budget':
        e=w.event_log[-1].model_copy(update={'origin':'rule:participant_budget'});w.event_log.append(e)
    elif case=='wrong_goal_identity':w.seed+=1
    elif case=='minor_at_consent':
        w.current_year+=1;w.characters[g.current_terms.participant_id].birth_year=w.current_year-18
    with pytest.raises(ValueError):goal.validate_committed_world(w)


def test_unrelated_authority_cannot_change_active_or_terminal(active):
    before=active.model_copy(deep=True);after=before.model_copy(deep=True)
    goal.withdraw(after,after.shared_ambition.current_terms.digest())
    goal.verify_goal_transition(before,after,'shared_ambition_decide')
    for action in ('relationship_interact','ambient_transition','choose_legacy','continue_as_heir','play_one_year'):
        with pytest.raises(ValueError):goal.verify_goal_transition(before,after,action)
    # Terminal is sticky even if attacker makes an internally coherent new goal history.
    with pytest.raises(ValueError):goal.verify_goal_transition(after,before,'shared_ambition_decide')


def test_ordinary_annual_prefix_and_exact_budget(active):
    before=active.model_copy(deep=True)
    for _ in range(3):
        state=api.current.get();api.play_planned_year(state.revision,'financial_focus');after=api.current.get().world
        goal.verify_goal_transition(before,after,'play_planned_year')
        before=after.model_copy(deep=True)
    assert before.shared_ambition.status=='achieved'
    tampered=before.model_copy(deep=True);m=tampered.shared_ambition.measurements[-1]
    tampered.event_log[m.budget_event_index].impacts['budget_cash_after_cents']+=1
    with pytest.raises(ValueError):goal.validate_committed_world(tampered)


def test_revision_after_prior_measurement(active):
    state=api.current.get();api.play_planned_year(state.revision,'financial_focus');before=api.current.get().world.model_copy(deep=True)
    args={**BASE,'review_year':2025,'participant_target_cents':300001}
    p=api.preview_shared_ambition(**args);assert p['response']=='accept'
    api.shared_ambition_propose(api.current.get().revision,**args,offer_digest=p['offer_digest']);after=api.current.get().world
    goal.verify_goal_transition(before,after,'shared_ambition_propose')
    assert after.shared_ambition.measurements==before.shared_ambition.measurements
    api.play_planned_year(api.current.get().revision,'financial_focus');goal.verify_goal_transition(after,api.current.get().world,'play_planned_year')


def test_same_year_death_closes_without_invalidating_prior_consent(active):
    from aetherweave.models.state import Event
    before=active.model_copy(deep=True);after=before.model_copy(deep=True);p=after.protagonist()
    p.death_year=after.current_year
    after.event_log.append(Event(year=after.current_year,category='health',title='Synthetic death',description='Death',involved=[p.id],tags=['death'],origin='rule:engine'))
    goal.close_invalid(after,cause_id=len(after.event_log)-1);after.current_year+=1
    goal.verify_goal_transition(before,after,'play_one_year')
    after.event_log[-2].tags=[]
    with pytest.raises(ValueError):goal.validate_committed_world(after)

@pytest.mark.parametrize('case',['orphan','gap','drop_consent'])
def test_actual_portable_import_boundary(active,case):
    import json
    import engine_case
    state=api.current.get();a,p=state.payloads();raw=json.loads(a)
    w=raw['world']
    if case=='orphan':w.pop('shared_ambition')
    elif case=='gap':w['current_year']+=1
    else:
        g=w['shared_ambition'];g['status']='countered';r=g['terms_history'][-1];r['consents']=[c for c in r['consents'] if c['actor_id']==r['terms']['participant_id']]
    cp=json.dumps({'active':json.dumps(raw,separators=(',',':')),'paused':p if state.paused else None},separators=(',',':'))
    with pytest.raises(ValueError):engine_case.validate_portable(cp,state.revision)


def test_actual_unrelated_world_commit_refuses_coherent_goal_removal(active):
    from aetherweave.simulation.engine import commit_staged_world
    before=active.model_copy(deep=True);after=before.model_copy(deep=True)
    goal.withdraw(after,after.shared_ambition.current_terms.digest())
    raw=before.model_dump_json()
    with pytest.raises(ValueError):commit_staged_world(before,after,action='relationship_interact')
    assert before.model_dump_json()==raw
