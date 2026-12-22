import pytest

from aetherweave.models import Event
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation.life_journal import life_journal, life_recap
from aetherweave.simulation import living_relationships


def snapshot(world):
    return world.model_dump_json()


def test_opt_in_recap_and_restart_no_mutation():
    world = create_initial_world(42)
    before = snapshot(world)
    assert life_recap(world, 1)["events"] == []
    assert life_recap(world, 1)["status"] == "opt_in_required"
    page = life_recap(world, 1, opt_in=True)
    assert snapshot(world) == before
    # Save/restart preserves the cursor at the committed revision.
    world = type(world).model_validate_json(before)
    quiet = life_recap(world, 1, page["next_cursor"], True)
    while quiet["has_more"]:
        quiet = life_recap(world, 1, quiet["next_cursor"], True)
    assert not life_recap(world, 1, quiet["next_cursor"], True)["new_events"]
    assert snapshot(world) == before


def test_commitment_remains_separate_and_new_event_is_reported():
    world = create_initial_world(42)
    page = life_recap(world, 1, opt_in=True)
    while page["has_more"]:
        page = life_recap(world, 1, page["next_cursor"], True)
    target = next(c["id"] for c in living_relationships.contacts(world)
                  if c["alive"] and any(o["id"] == "make_promise"
                     for o in living_relationships.scene(world, c["id"])["choices"]))
    living_relationships.interact(world, target, "make_promise")
    before = snapshot(world)
    result = life_recap(world, 2, page["next_cursor"], True)
    assert result["new_events"]
    assert result["upcoming_commitments"][0]["due_year"] == world.current_year + 1
    assert result["upcoming_commitments"][0]["event_index"] == result["events"][-1]["event_index"]
    assert all(e["year"] <= world.current_year for e in result["events"])
    assert snapshot(world) == before


def test_complete_journal_pagination_from_real_generated_life():
    world = create_initial_world(100)
    director = default_director(world)
    for _ in range(8):
        director.run_year(None)
    before = snapshot(world)
    page = life_journal(world, 9, limit=2)
    entries = page["events"]
    assert page["family"]["ancestors"]
    while page["has_more"]:
        page = life_journal(world, 9, page["next_cursor"], limit=2)
        entries += page["events"]
    assert [e["event_index"] for e in entries] == [
        i for i, e in enumerate(world.event_log) if e.year <= world.current_year]
    assert all(e["title"] == world.event_log[e["event_index"]].title[:120] for e in entries)
    assert snapshot(world) == before


def test_cursor_rejects_changed_history_another_life_or_revision():
    world = create_initial_world(42)
    for i in range(3):
        world.event_log.append(Event(year=world.current_year, category="social",
                                     title=f"record {i}", description="A recorded event"))
    page = life_journal(world, 1, limit=1)
    cursor = page["next_cursor"]
    assert cursor
    with pytest.raises(ValueError):
        life_journal(world, 2, cursor)
    with pytest.raises(ValueError):
        life_journal(create_initial_world(43), 1, cursor)
    changed = world.model_copy(deep=True)
    changed.event_log[0].description = "changed"
    with pytest.raises(ValueError):
        life_journal(changed, 1, cursor)
    recap = life_recap(world, 2, opt_in=True)["next_cursor"]
    with pytest.raises(ValueError):
        life_recap(world, 1, recap, True)
    with pytest.raises(ValueError):
        life_recap(changed, 3, recap, True)
    with pytest.raises(ValueError):
        life_recap(world, 2, cursor, True)
    with pytest.raises(ValueError):
        life_journal(world, 1, limit=True)


def test_real_multigenerational_journal_and_old_life_cursor_refusal():
    from aetherweave.simulation import continue_as_child, living_children_of_protagonist
    from aetherweave.simulation.actions import derive_options
    world = create_initial_world(5)
    parent = world.protagonist_id
    for _ in range(104):
        if world.protagonist().death_year is not None:
            break
        age = world.current_year - world.protagonist().birth_year
        choice = next(a for a in derive_options(world, age) if a.category == "family")
        default_director(world).run_year(choice)
    assert world.protagonist().death_year is not None
    child = living_children_of_protagonist(world)[0]
    cursor = life_recap(world, 105, opt_in=True)["next_cursor"]
    continue_as_child(world, child.id)
    with pytest.raises(ValueError):
        life_recap(world, 106, cursor, True)
    page = life_journal(world, 106, limit=20)
    assert parent in {p["id"] for p in page["family"]["ancestors"]}
    entries = list(page["events"])
    while page["has_more"]:
        restored = type(world).model_validate_json(snapshot(world))
        page = life_journal(restored, 106, page["next_cursor"], limit=20)
        entries.extend(page["events"])
    assert any(e["actor_id"] == parent or parent in e["recorded_participant_ids"] for e in entries)
    assert all(e["year"] <= world.current_year for e in entries)
