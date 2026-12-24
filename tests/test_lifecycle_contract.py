"""Cross-domain actual-engine controls on disposable fictional worlds."""
from __future__ import annotations
import random

import pytest

from aetherweave.agents.finances_agent import FinancesAgent
from aetherweave.models import Character, Relationship, WorldState, money, FamilyTree
from aetherweave.models.career import Occupation
from aetherweave.models.health import Condition
from aetherweave.simulation.engine import default_director, continue_as_child, TurnAbortedError
from aetherweave.simulation import living_relationships as living
from aetherweave.simulation import relationship_journey as journey
from aetherweave.simulation import shared_ambitions as goals
from aetherweave.simulation.lifecycle_contract import verify_budget_receipt, verify_lifecycle_transition


def create(*, age=35, income=60000, cash=10000):
    p = Character(id="p",name="Player",birth_year=2000-age,is_protagonist=True)
    n = Character(id="n",name="Contact",birth_year=1975)
    p.finances.liquid_savings=float(cash)
    n.finances.liquid_savings=10000.
    for person in (p,n):
        person.career.current_occupation=Occupation(title="Clerk",sector="service",income=float(income),income_unit="usd")
    w=WorldState(seed=42,current_year=2000,protagonist_id="p",characters={"p":p,"n":n},schema_version=2)
    for a,b in (("p","n"),("n","p")):
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=70.,affection=40.,salience=3.,last_interact_year=2000))
    return w


def child(w, cid, birth):
    w.characters[cid]=Character(id=cid,name=cid,birth_year=birth)
    for a,b,kind in (("p",cid,"parent_child"),(cid,"p","child_parent")):
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=70.,affection=70.,salience=3.,
                                   history=[{"year":birth,"kind":kind}]))


@pytest.mark.parametrize("income",[0,18000,22500,35000,60000,120000])
def test_budget_cohort_exact_and_monotonic(income):
    base=create(income=income)
    if income==0:
        base.protagonist().career.current_occupation=None
    with_child=base.model_copy(deep=True)
    child(with_child,"child",1990)
    sick=base.model_copy(deep=True)
    sick.protagonist().health.chronic_conditions=[Condition(name="fixture",severity=.7,onset_year=1999)]
    receipts=[]
    for w in (base,with_child,sick):
        money.migrate_world(w)
        before=w.model_copy(deep=True)
        events=FinancesAgent().tick(w,2000,lambda _:random.Random(0))
        e=next(e for e in events if "household_budget_v2" in e.tags)
        verify_budget_receipt(e)
        money.verify_transition(before,w)
        receipts.append(e.impacts)
        assert e.impacts["borrowing_cents"] <= 1200000
    a,b,c=receipts
    assert a["essential_cents"]==1800000
    assert b["essential_cents"]-a["essential_cents"]==400000
    assert c["essential_cents"]-a["essential_cents"]==300000
    assert c["gross_cents"] == a["gross_cents"]/2
    # Same income, age, opening cash, and RNG; added expenses never
    # increase spendable net position in this modeled allocation.
    assert b["cash_after_cents"]-b["debt_after_cents"] <= a["cash_after_cents"]-a["debt_after_cents"]
    assert c["cash_after_cents"]-c["debt_after_cents"] <= a["cash_after_cents"]-a["debt_after_cents"]


def test_combined_terminal_turn_closes_three_domains_archives_and_hands_off():
    w=create(age=106,income=60000,cash=50000)
    # Two adult descendants; no fabricated death, all regular 44 agents run.
    child(w,"heir",1950)
    child(w,"sibling",1952)
    w.current_year=1999
    living.interact(w,"n","appreciate")
    preview=journey.preview(w,"n","invite_date")
    assert preview["response"]=="accept"
    journey.decide(w,"n","invite_date",preview["offer_digest"])
    w.current_year=2000
    living.interact(w,"n","make_promise")
    terms=goals.make_terms(w,"n",protagonist_target_cents=100000,
        participant_target_cents=100000,protagonist_reserve_cents=0,
        participant_reserve_cents=0,review_year=2001,deadline_year=2003)
    offer=goals.preview(w,terms)
    assert offer["response"]=="accept"
    goals.propose(w,terms,offer["offer_digest"])
    money.migrate_world(w)
    before=w.model_copy(deep=True)
    result=default_director(w).run_year(None)
    assert result.death_occurred and w.current_year==2001
    assert w.protagonist().death_year==2000
    assert w.protagonist().finances.cents("annual_income")==0
    assert w.protagonist().career.current_occupation is None
    assert w.relationship_journey.status=="impossible"
    assert w.shared_ambition.status=="impossible"
    assert not w.shared_ambition.measurements
    assert not living._pending(w,settlement=True)
    assert any("cancelled" in m.tags for m in w.protagonist().memories)
    assert not any(e.origin=="rule:participant_budget" for e in w.event_log[len(before.event_log):])
    verify_lifecycle_transition(before,w,"play_one_year")
    estate=w.protagonist().finances.net_worth_cents
    old_total=sum(c.finances.net_worth_cents for c in w.characters.values())
    terminal=w.model_copy(deep=True)
    continue_as_child(w,"heir")
    assert w.protagonist_id=="heir" and w.current_year==2001
    assert sum(c.finances.net_worth_cents for c in w.characters.values())==old_total
    assert w.relationship_journey==terminal.relationship_journey
    assert w.shared_ambition==terminal.shared_ambition
    assert w.event_log==terminal.event_log
    assert w.characters["sibling"].finances==terminal.characters["sibling"].finances
    assert "p" in FamilyTree.from_graph(w.graph,character_ids=w.characters).parents["heir"]
    assert w.characters["p"].finances.net_worth_cents <= estate


def test_reject_new_death_without_evidence_atomically():
    from aetherweave.agents.base import AgentBase
    class LostDeath(AgentBase):
        name="fixture_lost_death"
        def tick(self,world,year,rng_factory):
            world.characters["n"].death_year=year
            return []
    w=create()
    raw=w.model_dump_json()
    d=default_director(w);d.register(LostDeath())
    with pytest.raises(TurnAbortedError,match="Annual commit refused"):
        d.run_year(None)
    assert w.model_dump_json()==raw


def test_receipt_one_cent_attack_rejected():
    w=create()
    event=FinancesAgent().tick(w,2000,lambda _:random.Random(1))[0]
    verify_budget_receipt(event)
    event.impacts["cash_after_cents"]+=1
    with pytest.raises(ValueError,match="reconcile"):
        verify_budget_receipt(event)


def test_room_prepayment_preserves_discretionary_basis_and_net_resources():
    from aetherweave.simulation.budget_policy import allocate
    from aetherweave.simulation.rental import PRICE

    for income in (0, 1, 2_100_000, 2_249_999, 2_250_000, 2_250_001, 4_340_000):
        for needs in (1_800_000, 2_100_000, 2_200_000, 2_500_000):
            for liquid in (PRICE, PRICE + 1, 2_000_000):
                for debt in (0, 1, 300_000):
                    for rate in (0.30, 0.70):
                        args = {"essential_cents": needs, "discretionary_rate": rate}
                        base = allocate(income, liquid, debt, **args)
                        paid = allocate(income, liquid - PRICE, debt, prepaid_cents=PRICE, **args)
                        assert paid.tax_cents == base.tax_cents
                        assert paid.discretionary_cents == base.discretionary_cents
                        assert paid.unmet_cents == base.unmet_cents
                        assert paid.essential_cents + PRICE == base.essential_cents
                        assert (paid.savings_credit_cents - paid.savings_draw_cents
                                + paid.debt_payment_cents - PRICE
                                == base.savings_credit_cents - base.savings_draw_cents
                                + base.debt_payment_cents)
    for invalid in (-1, 1.0, True, 1_800_001):
        with pytest.raises(ValueError):
            allocate(0, 0, 0, essential_cents=1_800_000, discretionary_rate=0.3, prepaid_cents=invalid)
