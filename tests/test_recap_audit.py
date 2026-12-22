"""Regression for committed life event recap, including legacy identity."""
from aetherweave.models import Event, WorldState
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation.living_relationships import world_updates


def pages(world):
    cursor = -1
    selected = []
    for _ in range(len(world.event_log) + 1):
        result = world_updates(world, cursor)
        selected.extend(result["events"])
        if not result["has_more"]:
            assert result["cursor"] == len(world.event_log) - 1
            assert not world_updates(world, result["cursor"])["events"]
            return selected
        assert len(result["events"]) == 20
        assert result["cursor"] > cursor
        cursor = result["cursor"]
    raise AssertionError("pagination did not terminate")


def test_real_lifetime_seed100_recap_survives_round_trip():
    from aetherweave.models import ActionIntent
    world = create_initial_world(100)
    for _ in range(110):
        result = default_director(world).run_year(ActionIntent(category="family", description="Invest in family"))
        if result.death_occurred:
            break
    assert world.protagonist().death_year is not None
    world = WorldState.model_validate_json(world.model_dump_json())
    before = world.model_dump_json()
    selected = pages(world)
    expected = [(i,e) for i,e in enumerate(world.event_log)
                if (e.origin == "agent:family" and set(e.tags) & {"birth","marriage","death"})
                or (e.origin == "rule:engine" and e.title.startswith("Death by "))]
    assert expected
    by_index = {x["event_index"]: x for x in selected}
    assert len(by_index) == len(selected)
    for i,e in expected:
        assert by_index[i]["title"] == e.title
        assert by_index[i]["year"] == e.year
    death = [e for e in selected if e["kind"] == "death" and e["origin"] == "rule:engine"]
    assert len(death) == 1
    assert death[0]["subject_id"] == world.protagonist_id
    assert before == world.model_dump_json()


def test_pagination_no_false_has_more_and_no_author_claims():
    world = create_initial_world(42)
    actor = world.protagonist_id
    for n in range(20):
        world.event_log.append(Event(year=world.current_year,category="career",title="Promotion",
                                   tags=["promo"],origin="agent:career",description="Record",involved=[actor]))
    world.event_log.extend([
        Event(year=world.current_year,category="family",title="Unconfirmed birth",
              tags=["birth"],origin="authored",description="Claimed birth",involved=[actor]),
        Event(year=world.current_year,category="social",title="Quiet event",
              tags=[],origin="agent:social",description="Not a major event",involved=[actor]),
    ])
    result = world_updates(world)
    assert len(result["events"]) == 20
    assert not result["has_more"]
    assert result["cursor"] == len(world.event_log)-1
    assert len(pages(world)) == 20


def test_older_same_year_name_collision_never_credits_current_heir():
    world = create_initial_world(42)
    from aetherweave.models import Character
    old = world.protagonist()
    old.death_year = world.current_year
    heir = Character(id="heir", name="Heir", birth_year=world.current_year - 1)
    other = Character(id="other", name="Other", birth_year=world.current_year - 20,
                      death_year=world.current_year)
    world.characters[heir.id] = heir
    world.characters[other.id] = other
    world.protagonist_id = heir.id
    world.event_log.append(Event(year=world.current_year,category="health",
                                 title="Death by old age",description="Cause: old age.",
                                 impacts={"vitality":-100.0},origin="rule:engine"))
    death = world_updates(world)["events"][0]
    assert death["subject_id"] is None
    assert death["scope"] == "world_history"
    assert heir.id not in death["participant_ids"]
    # A contemporaneous individual death record disambiguates that death.
    world.event_log.append(Event(year=world.current_year,category="family",
                                 title="Death of Other",description="Other dies.",
                                 involved=[other.id],tags=["death"],origin="agent:family"))
    death = world_updates(world)["events"][0]
    assert death["subject_id"] == old.id
    assert death["actor_basis"] == "legacy_evidence"
    assert death["recorded_participant_ids"] == []
    assert death["scope"] == "world_history"


def test_terminal_v2_recap_uses_recorded_subject_not_exact_vitality_delta():
    world=create_initial_world(42)
    person=world.protagonist()
    person.death_year=world.current_year
    world.event_log.append(Event(year=world.current_year, category="health",
                                 title="Death by old age", description="Recorded terminal year",
                                 impacts={"vitality":-37.5}, involved=[person.id],
                                 tags=["death","terminal_year"], origin="rule:engine"))
    recap=world_updates(world)["events"][0]
    assert recap["kind"]=="death"
    assert recap["subject_id"]==person.id and recap["actor_id"] is None
    assert recap["recorded_participant_ids"]==[person.id]
