"""Disposable adult lives; exact invitations, independent response, no forced milestones."""
import pytest
from aetherweave.models import WorldState
from aetherweave.simulation import everyday_agency as a, life_actions, relationship_journey as j
from test_everyday_agency_v024 import step
from test_shared_journeys_v024 import fixture, travel


def plan(kind):
    return [step(kind, 'n', 30)]


def test_marriage_talk_is_not_engagement():
    w = fixture(); travel(w, days=7)
    baseline = w.model_dump_json(); terms = plan('marriage_talk')
    q = a.preview(w, terms, 0)
    assert q['outcomes'][0]['response'] == 'accept' and w.model_dump_json() == baseline
    with pytest.raises(ValueError): a.decide(w, terms, 0, '0'*64)
    assert w.model_dump_json() == baseline
    a.decide(w, terms, 0, q['offer_digest'])
    receipt = w.event_log[-2]
    assert receipt.impacts['marriage_interest'] in (-1,0,1) and 'No engagement' in receipt.description
    assert w.relationship_journey.status == 'dating' and a.status(w)['contracts']['spouse_id'] is None
    before = WorldState.model_validate_json(baseline)
    life_actions.verify_transition(before,w,'life_action_decide',{'kind':'everyday','parameters':{'actions':terms,'budget_cents':0},'offer_digest':q['offer_digest']})
    restored = WorldState.model_validate_json(w.model_dump_json()); a.validate_committed_world(restored)
    assert restored.model_dump_json() == w.model_dump_json()


def test_private_intimacy_independent_consent_and_no_repeated_pressure():
    w = fixture();w.characters['n'].health.stress_load = .7; terms = plan('private_intimacy')
    q = a.preview(w, terms, 0); assert q['outcomes'][0]['response'] == 'decline'
    before = w.model_copy(deep=True); a.decide(w, terms, 0, q['offer_digest'])
    assert w.graph == before.graph and w.relationship_journey == before.relationship_journey
    assert w.event_log[-2].impacts['trust_delta'] == w.event_log[-2].impacts['affection_delta'] == 0
    w.characters['n'].health.stress_load = .1
    with pytest.raises(ValueError,match='previous refusal'): a.preview(w, terms, 0)
    w.current_year+=1; q = a.preview(w, terms, 0); assert q['outcomes'][0]['response'] == 'accept'
    a.decide(w, terms, 0, q['offer_digest'])
    assert 'details remain private' in w.event_log[-2].description and w.relationship_journey.status == 'dating'
    assert w.protagonist().finances == before.protagonist().finances
    w.event_log[-2].impacts['trust_delta']=100
    with pytest.raises(ValueError): a.validate_committed_world(w)

@pytest.mark.parametrize('kind',['marriage_talk','private_intimacy'])
def test_refuse_nonpartners_and_underage(kind):
    for w in (fixture(False), fixture()):
        w.characters['n'].birth_year = w.current_year-17
        with pytest.raises(ValueError): a.preview(w, plan(kind), 0)
    with pytest.raises(ValueError): a.preview(fixture(False),plan(kind),0)
    w=fixture()
    with pytest.raises(ValueError): a.preview(w,plan(kind)*2,0)
    q=j.preview(w,'n','withdraw');j.decide(w,'n','withdraw',q['offer_digest'])
    with pytest.raises(ValueError): a.preview(w,plan(kind),0)
