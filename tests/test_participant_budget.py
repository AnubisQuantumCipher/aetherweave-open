from __future__ import annotations

import pytest
from aetherweave.models import WorldState, money
from aetherweave.models.career import Occupation
from aetherweave.models.crime import CrimeRecord
from aetherweave.simulation.budget_policy import allocate
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation.participant_budget import (
    BudgetUnavailable, quote, advance_participant_budget,
)


def fixture():
    world = create_initial_world(42, ruleset_version=2)
    cid = f"mother_of_{world.protagonist_id}"
    npc = world.characters[cid]
    npc.career.current_occupation = Occupation(title="Teacher", sector="academia",
                                               income=60_000.0, income_unit="usd")
    npc.finances.liquid_savings = 4000.01
    npc.finances.debt_principal = 1000.01
    return world, cid


def test_quote_is_readonly_explicit_model_and_uses_recorded_dependents():
    w, cid = fixture()
    before = w.model_dump_json()
    q = quote(w, cid, reserve_cents=400_000)
    assert q.known and q.dependent_ids
    assert w.protagonist_id in q.dependent_ids
    assert q.owned_liquid_cents == 400_001
    assert q.debt_cents == 100_001
    assert q.eligible_readiness_cents == 1
    assert q.projected_gross_cents == 6_000_000
    assert q.projected_tax_cents == 1_200_000
    assert q.modeled_essential_cents == 1_800_000 + len(q.dependent_ids)*400_000
    assert q.projected_interest_cents == 5_000
    assert "no prior" in q.opening_balance_basis
    assert w.model_dump_json() == before


def test_exact_postings_one_actor_and_repeat_refusal():
    w, cid = fixture()
    money.migrate_world(w)
    before = w.model_copy(deep=True)
    q = quote(w, cid)
    result = advance_participant_budget(w, cid, completed_year=w.current_year,
                                        started_year=w.current_year, last_budget_year=None)
    w.event_log.append(result.event)
    assert result.cash_after_cents == q.owned_liquid_cents + q.projected_savings_cents - q.projected_draw_cents
    assert result.debt_after_cents == q.debt_cents + q.projected_interest_cents - q.projected_debt_service_cents
    assert result.event.impacts["budget_borrowing_cents"] == 0
    money.verify_transition(before,w)
    for k, c in w.characters.items():
        if k != cid:
            assert c.model_dump_json() == before.characters[k].model_dump_json()
    committed = w.model_dump_json()
    with pytest.raises(BudgetUnavailable):
        advance_participant_budget(w,cid,completed_year=w.current_year,
                                   started_year=w.current_year,last_budget_year=None)
    assert w.model_dump_json()==committed


def test_unemployment_shortfall_reserve_draw_no_borrow_and_unknown_refusal():
    w, cid = fixture()
    npc = w.characters[cid]
    npc.career.current_occupation = None
    q = quote(w,cid)
    assert q.known and q.status=="unemployed"
    assert q.projected_gross_cents==0
    assert q.projected_draw_cents==400_001 and q.projected_unmet_cents > 0
    r=advance_participant_budget(w,cid,completed_year=w.current_year,
                                  started_year=w.current_year,last_budget_year=None)
    assert r.cash_after_cents==0 and r.debt_after_cents == 105_001
    assert r.event.impacts["budget_borrowing_cents"]==0
    w, cid=fixture()
    w.characters[cid].career.current_occupation=Occupation(title="Unspecified",sector="tech",income=60.)
    q=quote(w,cid)
    assert not q.known and q.reason=="unknown_wage_unit"
    before=w.model_dump_json()
    with pytest.raises(BudgetUnavailable):
        advance_participant_budget(w,cid,completed_year=w.current_year,started_year=w.current_year,last_budget_year=None)
    assert w.model_dump_json()==before


def test_incarceration_freezes_and_no_self_minor_or_dead():
    w,cid=fixture()
    npc=w.characters[cid]
    npc.criminal_history.append(CrimeRecord(year=w.current_year,kind="fixture",caught=True,sentence_years=2))
    q=quote(w,cid)
    assert q.status=="incarcerated"
    r=advance_participant_budget(w,cid,completed_year=w.current_year,started_year=w.current_year,last_budget_year=None)
    assert r.cash_after_cents==q.owned_liquid_cents and r.debt_after_cents==q.debt_cents
    assert r.annual_income_cents==0
    assert not quote(w,w.protagonist_id).known
    npc.death_year=w.current_year
    assert not quote(w,cid).known


def test_allocation_boundaries_and_multi_year_serialized_replay():
    a=allocate(0,1,0,essential_cents=2,discretionary_rate=0.7)
    assert a.savings_draw_cents==1 and a.unmet_cents==1
    w,cid=fixture()
    money.migrate_world(w)
    checkpoints=[]
    def play(state):
        start=state.current_year
        last=None
        values=[]
        for _ in range(4):
            year=state.current_year
            before=state.model_copy(deep=True)
            r=advance_participant_budget(state,cid,completed_year=year,started_year=start,last_budget_year=last)
            state.event_log.append(r.event)
            money.verify_transition(before,state)
            last=year
            # Standalone budget component fixture, not a playable world: the
            # committed boundary must reject orphan budget receipts.
            # Exercise serialized annual inputs here; the real goal integration
            # tests exercise the full Director with mutually accepted terms.
            state.current_year += 1
            state=WorldState.model_validate_json(state.model_dump_json())
            values.append(state.model_dump_json())
        return values
    assert play(w.model_copy(deep=True)) == play(w.model_copy(deep=True))


def test_health_costs_and_missing_or_invalid_record_refuse():
    from aetherweave.models.health import Condition
    w,cid=fixture()
    npc=w.characters[cid]
    npc.health.chronic_conditions.append(Condition(name="fixture",severity=.8,onset_year=w.current_year))
    q=quote(w,cid)
    assert q.known and q.status=="hospitalized"
    assert q.projected_gross_cents==3_000_000
    assert q.modeled_essential_cents==1_800_000 + len(q.dependent_ids)*400_000+300_000
    w,cid=fixture()
    w.characters[cid].finances.liquid_savings=-1
    assert quote(w,cid).reason=="invalid_financial_input"
