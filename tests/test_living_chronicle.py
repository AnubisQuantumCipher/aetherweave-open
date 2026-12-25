import pytest

from aetherweave.models import WorldState
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation.life_journal import chronicle
from aetherweave.simulation import living_relationships as relationships


@pytest.mark.parametrize("view", ["life", "family", "threads", "finances"])
def test_chronicle_read_only_and_restart(view):
    world = create_initial_world(42)
    before = world.model_dump_json()
    result = chronicle(world, 7, view)
    assert result["revision"] == 7 and result["fictional"] and result["read_only"]
    assert result["protagonist_id"] == world.protagonist_id
    assert result == chronicle(WorldState.model_validate_json(before), 7, view)
    assert world.model_dump_json() == before
    assert chronicle(None, 0, view)["stage"] == "start"


def test_family_exact_and_finance_read():
    world = create_initial_world(42)
    result = chronicle(world, 1, "family")
    assert result["family"] == relationships.family_snapshot(world)
    finances = world.protagonist().finances
    view = chronicle(world, 1, "finances")
    for field, value in view["balances"].items():
        assert value == finances.cents(field)
    if finances.money_cents is not None:
        assert view["net_worth_cents"] == finances.net_worth_cents
    else:
        assert view["financial_basis"] == "legacy_rounded"


def test_open_commitment_and_recorded_resolution_not_invented():
    world = create_initial_world(42)
    target = next(c["id"] for c in relationships.contacts(world)
                  if c["age"] >= 5 and any(o["id"] == "make_promise" for o in relationships.scene(world, c["id"])["choices"]))
    relationships.interact(world, target, "make_promise")
    before = world.model_dump_json()
    view = chronicle(world, 2, "threads")
    proof = view["open_commitments"][0]["event_index"]
    assert view["open_commitments"][0]["contact_id"] == target
    assert view["recent_relationship_events"][0]["event_index"] == proof
    assert world.model_dump_json() == before
    default_director(world).run_year(None)
    from aetherweave.simulation import living_moments as moments
    args = (target, ["walk"], "social", 0)
    quote = moments.preview(world, *args)
    assert quote["response"] == "accept"
    moments.decide(world, *args, quote["offer_digest"])
    relationships.interact(world, target, "keep_promise", proof)
    before = world.model_dump_json()
    view = chronicle(world, 4, "threads")
    assert not view["open_commitments"]
    assert any(e["kind"] == "kept" and e["cause_id"] == proof for e in view["recent_relationship_events"])
    assert world.model_dump_json() == before


def test_unknown_view_refused():
    with pytest.raises(ValueError):
        chronicle(create_initial_world(42), 1, "invented")


def test_threads_with_actual_goal_consent_and_independent_initiatives():
    from aetherweave.models import Character
    from aetherweave.models.relationships import Relationship
    from aetherweave.models.career import Occupation
    from aetherweave.simulation import shared_ambitions, relationship_journey, npc_agency
    p = Character(id="p", name="Player", birth_year=1980, is_protagonist=True)
    n = Character(id="n", name="Contact", birth_year=1980)
    w = WorldState(seed=42, current_year=2000, protagonist_id="p", characters={"p":p,"n":n}, schema_version=2)
    for a,b in [("p","n"),("n","p")]:
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=70.,affection=40.,last_interact_year=2000))
    p.finances.liquid_savings=20000.
    n.finances.liquid_savings=10000.
    n.career.current_occupation=Occupation(title="Clerk",sector="service",income=70000.,income_unit="usd")
    p.finances.canonicalize()
    n.finances.canonicalize()
    relationships.interact(w,"n","appreciate")
    preview=relationship_journey.preview(w,"n","invite_date")
    relationship_journey.decide(w,"n","invite_date",preview["offer_digest"])
    terms=shared_ambitions.make_terms(w,"n",protagonist_target_cents=100000,participant_target_cents=100000,protagonist_reserve_cents=100000,participant_reserve_cents=100000,review_year=2001,deadline_year=2003)
    shared_ambitions.propose(w,terms,shared_ambitions.preview(w,terms)["offer_digest"])
    npc_agency.activate(w)
    before=w.model_dump_json()
    view=chronicle(w,4,"threads")
    assert view["relationship_journey"]["status"]==w.relationship_journey.status
    assert view["shared_goal"]["status"]==w.shared_ambition.status
    assert view["shared_goal"]["consent_event_indices"]==[c.event_index for c in w.shared_ambition.terms_history[-1].consents]
    assert view["npc_goals"][0]["event_index"]==w.npc_agency.tracks[0].activation_event_index
    assert view["shared_goal"]["last_measurement"] is None
    assert before==w.model_dump_json()
