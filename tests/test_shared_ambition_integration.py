"""Ordinary engine-generated adult life, not a scripted goal demo."""
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'integrations/sites/native/source'),str(ROOT/'integrations/chatgpt'),str(ROOT/'src')]
import headless_api as api
from continuity import Session
from aetherweave.simulation.shared_ambitions import validate_world

@pytest.fixture(scope='module')
def ordinary_adult():
    token=api.current.set(Session())
    try:
        card=api.start_life(42)
        for _ in range(23):
            assert card['stage']=='playing'
            card=api.play_one_year(card['revision'],'career' if any(x['id']=='career' for x in card['choices']) else 'drift')
        assert card['year']==2023 and card['age']==28
        # A real, explicitly chosen relationship event is necessary evidence.
        scene=api.relationship_scene('peer_2020_0')
        assert any(c['id']=='appreciate' for c in scene['choices'])
        card=api.relationship_interact(card['revision'],'peer_2020_0','appreciate',None)
        state=api.current.get();a,p=state.payloads();assert 'shared_ambition' not in a
        return a
    finally:api.current.reset(token)

BASE=dict(target_id='peer_2020_0',protagonist_target_cents=500000,participant_target_cents=300000,
          protagonist_reserve_cents=100000,participant_reserve_cents=0,review_year=2024,deadline_year=2026)


def test_ordinary_three_year_goal_achieves_and_recovers(ordinary_adult):
    token=api.current.set(Session.model_validate_json(ordinary_adult))
    try:
        before=api.current.get();w=before.world
        snapshots=before.payloads();preview=api.preview_shared_ambition(**BASE)
        assert preview['response']=='accept'
        for _ in range(100):assert api.preview_shared_ambition(**BASE)==preview
        assert api.current.get().payloads()==snapshots
        with pytest.raises(ValueError):api.shared_ambition_propose(before.revision,**BASE,offer_digest='0'*64)
        assert api.current.get().payloads()==snapshots
        card=api.shared_ambition_propose(before.revision,**BASE,offer_digest=preview['offer_digest'])
        assert card['year']==2023 and card['revision']==before.revision+1
        assert api.current.get().world.model_dump(exclude={'shared_ambition','event_log'})==w.model_dump(exclude={'shared_ambition','event_log'})
        assert api.shared_ambition_status()['stage']=='active'
        first=api.current.get().payloads()[0]
        for i,expected in enumerate(('active','active','achieved')):
            actual=api.play_planned_year(card['revision'],'financial_focus'); card=actual
            state=api.current.get();a,p=state.payloads();r=api.shared_ambition_status()
            assert r['stage']==expected and card['year']==2024+i
            assert len(r['goal']['measurements'])==i+1
            m=r['goal']['measurements'][-1]
            assert m['participant_liquid_cents']==(i+1)*141360
            assert state.world.event_log[m['budget_event_index']].impacts['budget_borrowing_cents']==0
            validate_world(state.world)
            api.current.set(Session.model_validate_json(a))
            assert api.current.get().payloads()==(a,p)
        final=api.current.get().payloads();assert api.shared_ambition_status()['current_readiness']['currently_compliant']
        # Exact replay of all three decisions produces exact checkpoint bytes.
        api.current.set(Session.model_validate_json(first));card=api.show_life_card()
        for _ in range(3):card=api.play_planned_year(card['revision'],'financial_focus')
        assert api.current.get().payloads()==final
    finally:api.current.reset(token)


@pytest.mark.parametrize('scenario',['counter_withdraw','decline','counter_expires'])
def test_ordinary_independent_outcomes(ordinary_adult,scenario):
    token=api.current.set(Session.model_validate_json(ordinary_adult))
    try:
        state=api.current.get();rev=state.revision
        terms={**BASE,'participant_target_cents':10000000} if scenario.startswith('counter') else {**BASE,'participant_reserve_cents':10000000}
        preview=api.preview_shared_ambition(**terms)
        assert preview['response']==('counter' if scenario.startswith('counter') else 'decline')
        card=api.shared_ambition_propose(rev,**terms,offer_digest=preview['offer_digest']);r=api.shared_ambition_status()
        assert r['stage']==('countered' if scenario.startswith('counter') else 'declined')
        assert card['year']==2023 and card['revision']==rev+1
        if scenario=='counter_withdraw':
            card=api.shared_ambition_decide(card['revision'],'confirm_counter',r['terms_digest'])
            r=api.shared_ambition_status();assert r['stage']=='active'
            api.shared_ambition_decide(card['revision'],'withdraw',r['terms_digest']);assert api.shared_ambition_status()['stage']=='withdrawn'
        elif scenario=='counter_expires':
            api.play_planned_year(card['revision'],'financial_focus');assert api.shared_ambition_status()['stage']=='expired'
        validate_world(api.current.get().world)
    finally:api.current.reset(token)
