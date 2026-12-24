"""Real action receipts, no live data, explicit adult agency and family continuity."""
import pytest
from aetherweave.models import WorldState
from aetherweave.models.family import FamilyTree
from aetherweave.simulation import everyday_agency as a, life_actions, life_extensions as x, living_relationships as relations, relationship_journey as journey
from aetherweave.simulation.conversational import voice_plan
from aetherweave.simulation.engine import default_director
from test_everyday_agency_v024 import step
from test_shared_journeys_v024 import fixture
from test_marriage_authority import household

def do(w,kind,subject,minutes=60):
    terms=[step(kind,subject,minutes)]
    before=w.model_copy(deep=True)
    q=a.preview(w,terms,0)
    assert before.model_dump_json()==w.model_dump_json()
    a.decide(w,terms,0,q["offer_digest"])
    life_actions.verify_transition(before,w,"life_action_decide",{"kind":"everyday","parameters":{"actions":terms,"budget_cents":0},"offer_digest":q["offer_digest"]})
    return q["outcomes"][0]

def interested(seed=None):
    w=fixture(False)
    if seed is not None: w.seed=seed
    relations.interact(w,"n","appreciate")
    q=journey.preview(w,"n","invite_date")
    journey.decide(w,"n","invite_date",q["offer_digest"])
    w.characters["n"].values_alignment["family"]=.9
    w.characters["n"].health.stress_load=.1
    return w

@pytest.mark.parametrize("kind", sorted(x.PREGNANCY))
def test_pregnancy_is_separate_and_birth_is_real(kind):
    seed=next(seed for seed in range(100) if x._pregnancy_draw(type("W",(),{"seed":seed})(),"p","n",kind,2000)<.65)
    w=interested(seed)
    with pytest.raises(ValueError,match="conversation"):
        a.preview(w,[step(kind,"n",60)],0)
    assert do(w,"family_talk","n")["impacts"]["family_interest"]==1
    out=do(w,kind,"n")
    assert out["impacts"]["pregnancy"]==1
    assert len(w.characters)==2 and not FamilyTree.from_graph(w.graph,character_ids=w.characters).children_of("p")
    r=x.pregnancy_records(w)[0]
    assert r["gestational_parent_id"]==("p" if kind=="pregnancy_self" else "n")
    with pytest.raises(ValueError): a.preview(w,[step(kind,"n",60)],0)
    w=WorldState.model_validate_json(w.model_dump_json())
    assert voice_plan(w,1)["family_plan_records"]==x.pregnancy_records(w)
    # Advance exactly two ordinary annual turns, not artificially jumping the clock.
    first=default_director(w).run_year()
    assert x.pregnancy_records(w)[0]["status"]=="pregnant"
    clone=w.model_copy(deep=True)
    second=default_director(w).run_year()
    default_director(clone).run_year()
    assert w.model_dump_json()==clone.model_dump_json()
    r=x.pregnancy_records(w)[0]
    assert r["status"]=="birth", r
    kid=r["child_id"]
    assert FamilyTree.from_graph(w.graph,character_ids=w.characters).parents[kid]=={"p","n"}
    child=w.characters[kid]
    child.health.mental_stability=50.
    before=child.health.mental_stability
    do(w,"parent_time",kid)
    assert w.characters[kid].health.mental_stability>before
    restored=WorldState.model_validate_json(w.model_dump_json());life_actions.validate_committed_world(restored)
    assert restored.model_dump_json()==w.model_dump_json()
    restored.event_log[r["resolution_event"]].cause_id=0
    with pytest.raises(ValueError):life_actions.validate_committed_world(restored)

def test_decline_and_no_fabricated_pregnancy():
    w=interested()
    w.characters["n"].values_alignment["family"]=.1
    q=do(w,"family_talk","n")
    assert q["impacts"]["family_interest"] == -1.
    with pytest.raises(ValueError):a.preview(w,[step("pregnancy_partner","n",60)],0)
    assert not x.pregnancy_records(w)
    w=interested();do(w,"family_talk","n")
    w.characters["n"].health.stress_load=.9
    q=do(w,"pregnancy_partner","n")
    assert q["response"]=="decline" and not x.pregnancy_records(w)
    with pytest.raises(ValueError):a.preview(w,[step("pregnancy_self","n",60)],0)

def test_personal_intention_readback_and_change():
    w=interested()
    for domain in x.DOMAINS:
        do(w,"set_intention",domain)
    w.protagonist().health.stress_load=.5
    report=voice_plan(w,7)["personal_life_threads"]
    assert {r["domain"] for r in report}==set(x.DOMAINS)
    assert report==a.status(w)["contracts"]["family_planning"]["intentions"]
    assert voice_plan(w,7,objective="wellbeing")["personal_life_threads"]==report
    do(w,"clear_intention","health")
    assert "health" not in {r["domain"] for r in x.intentions(w,"p")}
    with pytest.raises(ValueError):a.preview(w,[step("clear_intention","health",60)],0)

def test_household_responsibilities_require_shared_home():
    with pytest.raises(ValueError):a.preview(interested(),[step("household_work","n",60)],0)
    w=household(); w.characters["n"].health.stress_load=.4
    old=w.characters["n"].health.stress_load
    do(w,"household_work","n")
    assert w.characters["n"].health.stress_load<old

def test_nonparent_and_multi_intent_refusals():
    w=fixture(False)
    w.characters["n"].birth_year=1990
    with pytest.raises(ValueError):a.preview(w,[step("child_learning","n",60)],0)
    with pytest.raises(ValueError):a.preview(w,[step("set_intention","career"),step("clear_intention","career")],0)

def test_accepted_attempt_can_produce_no_pregnancy():
    kind="pregnancy_partner"
    seed=next(seed for seed in range(100) if x._pregnancy_draw(type("W",(),{"seed":seed})(),"p","n",kind,2000)>=.65)
    w=interested(seed);do(w,"family_talk","n")
    assert do(w,kind,"n")["impacts"]["pregnancy"]==0
    assert not x.pregnancy_records(w)
    assert not FamilyTree.from_graph(w.graph,character_ids=w.characters).children_of("p")

def test_terminal_closure_and_no_fabricated_birth(monkeypatch):
    from aetherweave.simulation import engine
    seed=next(seed for seed in range(100) if x._pregnancy_draw(type("W",(),{"seed":seed})(),"p","n","pregnancy_partner",2000)<.65)
    w=interested(seed);do(w,"family_talk","n");do(w,"pregnancy_partner","n")
    monkeypatch.setattr(engine,"mortality_probability",lambda *a,**k:1.)
    default_director(w).run_year()
    assert w.protagonist().death_year is not None
    assert x.pregnancy_records(w)[0]["status"]=="closed_unresolved"
    assert len(w.characters)==2
    life_actions.validate_committed_world(w)

def test_child_learning_survives_heir_handoff(monkeypatch):
    from aetherweave.simulation import engine
    seed=next(seed for seed in range(100) if x._pregnancy_draw(type("W",(),{"seed":seed})(),"p","n","pregnancy_partner",2000)<.65)
    w=interested(seed);do(w,"family_talk","n");do(w,"pregnancy_partner","n")
    monkeypatch.setattr(engine,"mortality_probability",lambda *a,**k:0.)
    for _ in range(6):default_director(w).run_year()
    r=x.pregnancy_records(w)[0];kid=r["child_id"]
    assert w.current_year-w.characters[kid].birth_year>=5
    before=w.characters[kid].career.human_capital
    do(w,"child_learning",kid)
    assert w.characters[kid].career.human_capital>before
    measured=w.characters[kid].career.human_capital
    do(w,"set_intention","family")
    monkeypatch.setattr(engine,"mortality_probability",lambda *a,**k:1.)
    default_director(w).run_year()
    retained=w.characters[kid].career.human_capital
    history=w.event_log.copy()
    engine.continue_as_child(w,kid)
    assert w.protagonist().career.human_capital==retained and retained>=measured
    assert w.event_log==history
    assert not x.intentions(w,kid)
    assert FamilyTree.from_graph(w.graph,character_ids=w.characters).parents[kid]=={"p","n"}
    life_actions.validate_committed_world(WorldState.model_validate_json(w.model_dump_json()))
