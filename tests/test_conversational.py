"""Voice views use saved offers and event facts but cannot mutate them."""
import pytest

from aetherweave.models import Event, WorldState
from aetherweave.simulation.engine import create_initial_world
from aetherweave.simulation import conversational as c, living_relationships as r, year_plan as y


@pytest.mark.parametrize("seed", [0, 42, 100])
def test_voice_returns_three_real_plans(seed):
    world = create_initial_world(seed)
    before = world.model_dump_json()
    card = c.voice_plan(world, 1)
    offers = y.describe(world)["choices"]
    assert card["read_only"] and card["revision"] == 1
    assert card["year"] == world.current_year
    assert 1 <= len(card["choices"]) <= 3
    assert card["total_choices"] == len(offers)
    assert all(item in offers for item in card["choices"])
    assert "explicitly chooses" in card["commit_instruction"]
    assert "not forecasts" in card["uncertainty"]
    for item in card["choices"]:
        detail = c.voice_plan(world, 1, item["id"])
        assert detail["selected"] == item
        if item["target_id"]:
            assert detail["contact_context"]["plan_targets_contact"]
    assert world.model_dump_json() == before


def test_targeted_followup_does_not_guarantee_relationship_change():
    world = create_initial_world(42)
    target = r.contacts(world)[0]["id"]
    card = c.voice_plan(world, 7, "health_focus", target)
    assert card["contact_context"]["contact_id"] == target
    assert not card["contact_context"]["plan_targets_contact"]
    assert "Unknown" in card["contact_context"]["future_response"]
    for bad in ("invented", "x" * 81, True):
        with pytest.raises(ValueError):
            c.voice_plan(world, 7, bad)
    assert not c.voice_plan(world, 7, blocked=True)["choices"]
    assert not c.voice_plan(world, 1000)["choices"]
    with pytest.raises(ValueError):
        c.voice_plan(world, 7, "health_focus", blocked=True)
    with pytest.raises(ValueError):
        c.voice_plan(world, True)


def test_exact_memory_year_and_direction_survive_reload():
    world = create_initial_world(42)
    target = next(c["id"] for c in r.contacts(world) if c["age"] >= 5)
    unrelated = next(i["id"] for i in r.contacts(world) if i["id"] != target)
    event = r.interact(world, target, "make_promise")
    promise_index = len(world.event_log) - 1
    previous = world.current_year
    world.event_log.append(Event(year=previous, category="social", title="Unrelated",
                                 description="Not shared with target", involved=[world.protagonist_id, unrelated]))
    world = WorldState.model_validate_json(world.model_dump_json())
    before = world.model_dump_json()
    view = c.contact_brief(world, 9, target, "future outcome", previous)
    assert view["revision"] == 9 and view["read_only"]
    assert view["requested_memory_year"] == previous
    actual = next(m for m in view["memories"] if m["event_index"] == promise_index)
    assert actual["description"] == event.description and actual["year"] == previous
    assert all(m["title"] != "Unrelated" for m in view["memories"])
    assert view["pending_promises"][0]["event_index"] == promise_index
    assert view["attitudes"]["contact_toward_player"]["trust"] == round(world.graph.get(target, world.protagonist_id).trust, 2)
    assert not c.contact_brief(world, 9, target, memory_year=previous-1)["memories"]
    assert c.contact_brief(world, 9, target, blocked=True)["choices"] == []
    assert c.contact_brief(world, 1000, target)["choices"] == []
    for bad in (True, previous + 1, -1):
        with pytest.raises(ValueError):
            c.contact_brief(world, 9, target, memory_year=bad)
    assert world.model_dump_json() == before


def test_recorded_direct_effect_is_measured_only_after_commit():
    world = create_initial_world(42)
    card = c.voice_plan(world, 1, "health_focus")
    _, receipt = y.run(world, card["selected"]["id"])
    assert world.current_year == card["year"] + 1
    restored = WorldState.model_validate_json(world.model_dump_json())
    assert c.voice_plan(restored, 2) == c.voice_plan(world, 2)
    assert receipt["path_evidence"]


def test_unrecorded_inbound_attitude_is_unknown_not_a_measurement():
    world = create_initial_world(42)
    target = r.contacts(world)[0]["id"]
    actor = world.protagonist_id
    from aetherweave.models.relationships import Relationship
    world.graph.upsert(Relationship(from_id=actor, to_id=target, trust=72.0))
    world.graph.edges.pop((target, actor), None)
    before = world.model_dump_json()
    result = c.contact_brief(world, 3, target)
    assert result["trust"] is None and result["affection"] is None
    assert result["attitudes"]["contact_toward_player"] is None
    assert result["attitudes"]["player_toward_contact"]["trust"] == 72.0
    assert world.model_dump_json() == before


def test_exact_year_memory_view_is_bounded_and_ignores_future_or_unrelated_records():
    world = create_initial_world(42)
    target = r.contacts(world)[0]["id"]
    year = world.current_year
    for i in range(9):
        world.event_log.append(Event(year=year, category="social", title="x" * 200,
                                     description=("y" * 550) + str(i),
                                     involved=[world.protagonist_id, target]))
    world.event_log.append(Event(year=year + 1, category="social", title="Future", description="Not yet",
                                 involved=[world.protagonist_id, target]))
    result = c.contact_brief(world, 1, target, memory_year=year)
    assert len(result["memories"]) == 6
    assert all(m["year"] == year and len(m["title"]) <= 160 and len(m["description"]) <= 500
               for m in result["memories"])
    assert [m["event_index"] for m in result["memories"]] == sorted(
        [m["event_index"] for m in result["memories"]], reverse=True)
