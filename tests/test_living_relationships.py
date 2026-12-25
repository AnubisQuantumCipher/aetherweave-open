import pytest

from aetherweave.models import Event, WorldState
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation import living_relationships as r


def fixture():
    w = create_initial_world(42)
    target = "mother_of_prot_42"
    return w, target


def test_read_is_pure_and_scoped():
    w, t = fixture()
    other = next(x["id"] for x in r.contacts(w) if x["id"] != t)
    w.event_log.append(Event(year=w.current_year, category="social", title="Other", description="Secret unrelated event", involved=[w.protagonist_id, other]))
    before = w.model_dump_json()
    assert not r.scene(w, t, "secret")["memories"]
    assert w.model_dump_json() == before
    with pytest.raises(ValueError):
        r.scene(w, "invented")
    with pytest.raises(ValueError):
        r.scene(w, t, "x" * 201)


def test_promise_keep_roundtrip_exact_once():
    w, t = fixture()
    year = w.current_year
    event = r.interact(w, t, "make_promise")
    index = len(w.event_log) - 1
    assert event.impacts["due_year"] == year + 1
    assert w.current_year == year
    with pytest.raises(ValueError):
        r.interact(w, t, "keep_promise", index)
    with pytest.raises(ValueError):
        r.interact(w, t, "make_promise")
    w = WorldState.model_validate_json(w.model_dump_json())
    w.current_year += 1
    from aetherweave.simulation import living_moments as moments
    args = (t, ["walk"], "social", 0)
    quote = moments.preview(w, *args)
    assert quote["response"] == "accept"
    moments.decide(w, *args, quote["offer_digest"])
    before = w.graph.get(t, w.protagonist_id).trust
    with pytest.raises(ValueError):
        r.interact(w, t, "keep_promise", True)
    with pytest.raises(ValueError):
        r.interact(w, t, "keep_promise", index + 1)
    e = r.interact(w, t, "keep_promise", index)
    assert e.cause_id == index
    assert w.graph.get(t, w.protagonist_id).trust - before == e.impacts["trust_delta"]
    assert e.impacts["trust_delta"] > 0
    assert w.characters[t].memories[-1].tags[-1] == f"event_index:{len(w.event_log)-1}"
    assert r.scene(w, t)["pending_promises"] == []
    with pytest.raises(ValueError):
        r.interact(w, t, "keep_promise", index)
    assert not r.settle_promises(w)


def test_missed_promise_apology_no_rewrite():
    w, t = fixture()
    r.interact(w, t, "make_promise")
    i = len(w.event_log) - 1
    w.current_year += 2
    events = r.settle_promises(w)
    assert len(events) == 1 and events[0].cause_id == i
    assert events[0].impacts["trust_delta"] < 0
    assert not r.settle_promises(w)
    old = w.event_log[i].model_dump()
    w.current_year += 1
    missed = len(w.event_log)-1
    assert r.interact(w, t, "apologize", missed).cause_id == missed
    assert w.event_log[i].model_dump() == old
    w.current_year += 1
    with pytest.raises(ValueError):
        r.interact(w, t, "apologize", missed)


def test_death_closes_without_penalty():
    w, t = fixture()
    r.interact(w, t, "make_promise")
    before = w.graph.get(t, w.protagonist_id).trust
    w.characters[t].death_year = w.current_year
    w.current_year += 1
    events = r.settle_promises(w)
    assert len(events) == 1 and events[0].tags[-1] == "cancelled"
    assert w.graph.get(t, w.protagonist_id).trust == before
    assert not r.scene(w, t)["choices"]


def test_director_handles_due_year_without_mutating_history():
    w, t = fixture()
    r.interact(w, t, "make_promise")
    i = len(w.event_log) - 1
    default_director(w).run_year(None)
    assert r.scene(w, t)["pending_promises"][0]["event_index"] == i
    result = default_director(w).run_year(None)
    assert any(e.cause_id == i and e.origin == r.ORIGIN and e.year == result.year for e in result.events)
    assert not r.scene(w, t)["pending_promises"]


def test_character_personality_and_memory_determinism():
    w, t = fixture()
    other = w.model_copy(deep=True)
    a = r.interact(w, t, "appreciate")
    b = r.interact(other, t, "appreciate")
    assert a == b
    assert w.model_dump_json() == other.model_dump_json()
    assert r.scene(w, t, "appreciation")["memories"][0]["event_index"] == len(w.event_log)-1


def test_heir_can_hear_parent_generation_event_but_not_claim_it():
    from aetherweave.models import Character
    from aetherweave.models.relationships import Relationship
    w, target = fixture()
    parent = w.protagonist_id
    # A real shared event persists when a child becomes the next protagonist.
    prior = r.interact(w, target, "appreciate")
    heir = "fixture-heir"
    w.characters[heir] = Character(id=heir, name="Fixture Heir", birth_year=w.current_year)
    w.graph.upsert(Relationship(from_id=parent, to_id=heir, history=[{"kind": "parent_child"}]))
    w.graph.upsert(Relationship(from_id=target, to_id=heir))
    w.protagonist_id = heir
    story = r.scene(w, target, "appreciation")
    assert any(m["scope"] == "parent_generation_event" and m["description"] == prior.description for m in story["memories"])
    assert story["reflection"]["kept"] == story["reflection"]["broken_or_missed"] == 0
    assert story["pending_promises"] == []


def test_broken_promise_is_explicit_and_irreversible_in_history():
    w,t=fixture()
    r.interact(w,t,"make_promise")
    i=len(w.event_log)-1
    w.current_year+=1
    ev=r.interact(w,t,"break_promise",i)
    assert ev.cause_id==i and ev.impacts["trust_delta"]<0
    assert r.scene(w,t)["reflection"]["broken_or_missed"]==1
    assert r.scene(w,t)["pending_promises"]==[]
    assert not r.settle_promises(w)


def test_support_gift_moves_real_fictional_money_without_minting():
    w,t=fixture()
    with pytest.raises(ValueError):
        r.interact(w,t,"gift_support")
    w.current_year=w.protagonist().birth_year+18
    w.protagonist().finances.liquid_savings=125.0
    w.characters[t].finances.liquid_savings=10.0
    ev=r.interact(w,t,"gift_support")
    assert ev.impacts["gift_amount"]==50
    assert w.protagonist().finances.liquid_savings==75
    assert w.characters[t].finances.liquid_savings==60
    with pytest.raises(ValueError):
        r.interact(w,t,"gift_support")


def test_family_tree_and_update_cursor_read_only():
    w,t=fixture()
    r.interact(w,t,"make_promise")
    before=w.model_dump_json()
    family=r.family_snapshot(w)
    assert any(n["is_player"] for n in family["nodes"])
    assert len(family["nodes"])<=48
    updates=r.world_updates(w)
    assert updates["events"][-1]["kind"]=="promise"
    assert not r.world_updates(w,updates["cursor"])["events"]
    assert w.model_dump_json()==before
    with pytest.raises(ValueError):
        r.world_updates(w,True)
