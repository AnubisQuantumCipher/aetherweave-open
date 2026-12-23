import copy
import pytest
from aetherweave.models.state import WorldState, Character, Event
from aetherweave.models.relationships import Relationship
from aetherweave.models.career import Occupation
from aetherweave.models.shared_ambition import Terms, SharedAmbition
from aetherweave.simulation import shared_ambitions as goal
from aetherweave.simulation.participant_budget import advance_participant_budget


def fixture():
    p=Character(id="p",name="Player",birth_year=1980)
    n=Character(id="n",name="Contact",birth_year=1980)
    w=WorldState(seed=42,current_year=2000,protagonist_id="p",characters={"p":p,"n":n},schema_version=2)
    p.finances.liquid_savings=20000.;n.finances.liquid_savings=10000.
    n.career.current_occupation=Occupation(title="Clerk",sector="service",income=70000.,income_unit="usd")
    w.graph.upsert(Relationship(from_id="n",to_id="p",trust=70.))
    w.event_log.append(Event(year=2000,category="social",title="Known contact",description="Conversation",involved=["p","n"],origin="rule:fixture"))
    p.finances.canonicalize();n.finances.canonicalize()
    return w


def terms(w,**kw):
    return goal.make_terms(w,"n",**({"protagonist_target_cents":100000,"participant_target_cents":100000,"protagonist_reserve_cents":100000,"participant_reserve_cents":100000,"review_year":2001,"deadline_year":2003}|kw))


def start(w,**kw):
    t=terms(w,**kw);return goal.propose(w,t,goal.preview(w,t)["offer_digest"])


def annual(w):
    g=w.shared_ambition;t=g.current_terms
    r=advance_participant_budget(w,"n",completed_year=w.current_year,started_year=t.start_year,last_budget_year=g.last_budget_year,reserve_cents=t.participant_reserve_cents)
    w.event_log.append(r.event)
    return goal.settle_year(w,completed_year=w.current_year,budget_event_index=len(w.event_log)-1)


def test_read_and_preview_exact_no_mutation():
    w=fixture();raw=w.model_dump_json();t=terms(w)
    a=goal.preview(w,t)
    for _ in range(100):assert goal.preview(w,t)==a
    assert raw==w.model_dump_json() and "shared_ambition" not in w.model_dump()
    assert a["response"]=="accept"
    assert WorldState.model_validate_json(raw).model_dump_json()==raw


def test_accept_and_reject_duplicate_and_forged_digest():
    w=fixture();t=terms(w);a=goal.preview(w,t);raw=w.model_dump_json()
    with pytest.raises(ValueError):goal.propose(w,t,"0"*64)
    assert raw==w.model_dump_json()
    g=goal.propose(w,t,a["offer_digest"]);assert g.status=="active" and g.terms_history[-1].both_accepted()
    assert w.current_year==2000 and w.protagonist().finances.liquid_savings==20000.
    assert w.graph.get("n","p").trust==70.
    raw=w.model_dump_json()
    with pytest.raises(ValueError):goal.propose(w,t,a["offer_digest"])
    assert raw==w.model_dump_json()
    restored=WorldState.model_validate_json(raw);goal.validate_world(restored);assert restored.model_dump_json()==raw


def test_counter_exact_and_no_transfer():
    w=fixture();t=terms(w,participant_target_cents=100000000)
    a=goal.preview(w,t);assert a["response"]=="counter"
    g=goal.propose(w,t,a["offer_digest"]);assert g.status=="countered"
    assert len(g.terms_history)==2
    assert [c.actor_id for c in g.terms_history[-1].consents]==["n"]
    raw=w.model_dump_json()
    with pytest.raises(ValueError):goal.confirm_counter(w,t.digest())
    assert raw==w.model_dump_json()
    g=goal.confirm_counter(w,g.current_terms.digest());assert g.status=="active" and g.terms_history[-1].both_accepted()
    assert w.characters["n"].finances.liquid_savings==10000. and w.current_year==2000


def test_counter_expiration():
    w=fixture();g=start(w,participant_target_cents=100000000);assert g.status=="countered"
    g=goal.settle_year(w,completed_year=2000);assert g.status=="expired" and not g.measurements
    with pytest.raises(ValueError):goal.confirm_counter(w,g.current_terms.digest())


@pytest.mark.parametrize("condition",["trust","goal","reserve","minor","dead","unknown","no_contact","unknown_wage"])
def test_npc_independent_refusal(condition):
    w=fixture();kwargs={}
    if condition=="trust":w.graph.get("n","p").trust=0.
    elif condition=="goal":w.characters["n"].values_alignment["stability"]=0.
    elif condition=="reserve":kwargs["participant_reserve_cents"]=2000000
    elif condition=="minor":w.characters["n"].birth_year=1985
    elif condition=="dead":w.characters["n"].death_year=1999
    elif condition=="unknown":w.characters.pop("n")
    elif condition=="no_contact":w.event_log=[]
    elif condition=="unknown_wage":w.characters["n"].career.current_occupation=Occupation(title="Ambiguous",income=80.)
    t=terms(w,**kwargs);raw=w.model_dump_json()
    if condition in ("minor","dead","unknown","no_contact"):
        with pytest.raises(ValueError):goal.preview(w,t)
    else:
        r=goal.preview(w,t);assert r["response"] in ("decline","refuse")
        if condition=="unknown_wage":assert r["response"]=="refuse"
    assert w.model_dump_json()==raw


def test_annual_measurement_actual_and_terminal_sticky():
    w=fixture();start(w);g=annual(w);assert g.status=="achieved" and g.measurements[0].achieved
    assert g.measurements[0].participant_ready_cents==100000
    raw=w.model_dump_json();assert goal.settle_year(w,completed_year=2000)==g;assert w.model_dump_json()==raw
    restored=WorldState.model_validate_json(raw);goal.validate_world(restored)
    # Historical achievement does not transfer cash or resurrect consent.
    assert restored.protagonist().finances.liquid_savings==20000.


def test_debt_and_reserve_not_achieved_then_expired():
    w=fixture();start(w,deadline_year=2001);w.protagonist().finances.post("debt_principal",credit=1)
    g=annual(w);assert g.status=="expired" and not g.measurements[-1].achieved


def test_revised_terms_require_new_mutual_consent():
    w=fixture();old=start(w);new=terms(w,protagonist_target_cents=100001)
    preview=goal.preview(w,new);g=goal.propose(w,new,preview["offer_digest"])
    assert g.status=="active" and len(g.terms_history)==2
    assert g.current_terms.digest()!=old.current_terms.digest()
    assert g.terms_history[0]==old.terms_history[0]
    with pytest.raises(ValueError):goal.withdraw(w,old.current_terms.digest())
    assert goal.withdraw(w,g.current_terms.digest()).status=="withdrawn"


@pytest.mark.parametrize("cause",["death","succession","unknown_budget"])
def test_close_without_inherited_consent(cause):
    w=fixture();start(w)
    if cause=="death":w.characters["n"].death_year=2000;g=goal.close_invalid(w)
    elif cause=="succession":w.protagonist_id="n";g=goal.close_invalid(w)
    else:g=goal.close_unavailable(w,completed_year=2000,reason="unknown_wage_unit")
    assert g.status=="impossible" and not g.measurements
    goal.validate_world(w)


def test_tampered_budget_or_consent_refused():
    w=fixture();g=start(w)
    fake=Event(year=2000,category="world",title="Fake",description="Bad",origin="rule:participant_budget",involved=["n"])
    w.event_log.append(fake);raw=w.model_dump_json()
    with pytest.raises(ValueError):goal.settle_year(w,completed_year=2000,budget_event_index=len(w.event_log)-1)
    assert w.model_dump_json()==raw
    w.event_log[g.terms_history[-1].consents[-1].event_index].actor_id="p"
    with pytest.raises(ValueError):goal.validate_world(w)


@pytest.mark.parametrize("field,val",[("participant_target_cents",True),("participant_reserve_cents",-1),("combined_target_cents",200001),("version",17),("policy_version",True),("deadline_year",2010),("participant_id","p")])
def test_invalid_terms_strict(field,val):
    w=fixture();t=terms(w);raw=t.model_dump();raw[field]=val
    with pytest.raises(ValueError):Terms.model_validate(raw)


def test_decline_records_npc_refusal_without_affection_or_money():
    w=fixture();w.graph.get("n","p").trust=4.;g=start(w)
    assert g.status=="declined" and g.terms_history[-1].consents[-1].decision=="decline"
    assert w.graph.get("n","p").trust==4. and w.characters["n"].finances.liquid_savings==10000.
    goal.validate_world(WorldState.model_validate_json(w.model_dump_json()))


def test_npc_policy_does_not_use_private_player_money():
    w=fixture();clone=w.model_copy(deep=True);clone.protagonist().finances.post("debt_principal",credit=1000000)
    assert goal.preview(w,terms(w))==goal.preview(clone,terms(clone))


def test_active_year_duplicate_and_multiple_settlements():
    w=fixture();start(w,protagonist_target_cents=9000000);g=annual(w);assert g.status=="active"
    raw=w.model_dump_json()
    with pytest.raises(ValueError):goal.settle_year(w,completed_year=2000,budget_event_index=g.measurements[-1].budget_event_index)
    assert w.model_dump_json()==raw
    w.current_year+=1;g=annual(w);assert len(g.measurements)==2 and g.status=="active"
    w.current_year+=1;g=annual(w);assert len(g.measurements)==3 and g.status=="expired"
    goal.validate_world(WorldState.model_validate_json(w.model_dump_json()))


def test_counter_cannot_be_confirmed_after_private_npc_change():
    w=fixture();g=start(w,participant_target_cents=100000000);w.graph.get("n","p").trust=0.
    raw=w.model_dump_json()
    with pytest.raises(ValueError):goal.confirm_counter(w,g.current_terms.digest())
    assert raw==w.model_dump_json()


def test_measurement_event_tamper_refused():
    w=fixture();start(w);g=annual(w)
    w.event_log[g.measurements[0].event_index].impacts["participant_ready_cents"]+=1
    with pytest.raises(ValueError):goal.validate_world(w)


def test_local_persistence_refuses_coherent_goal_rollback():
    w=fixture();g=start(w);goal.withdraw(w,g.current_terms.digest());before=w.model_copy(deep=True)
    w.event_log=[e for e in w.event_log if e.origin!=goal.ORIGIN];w.shared_ambition=None
    goal.validate_committed_world(w)
    with pytest.raises(ValueError):goal.verify_goal_persistence(before,w)
    goal.verify_goal_persistence(before,before.model_copy(deep=True))
