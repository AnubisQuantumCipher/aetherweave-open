"""ChildrenGrowthAgent unit tests.

Validates:
  - Milestone event fires for each of {5, 13, 18, 25} as the child ages.
  - Same (child, age) pair never re-fires across repeated ticks.
  - Non-milestone ages are ignored; non-direct descendants (grandkids)
    don't trigger.
"""
from __future__ import annotations

from aetherweave.agents.children_growth_agent import ChildrenGrowthAgent
from aetherweave.models import (
    Character,
    Event,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _wire_parent_child(ws: WorldState, parent_id: str, child_id: str, year: int) -> None:
    """Mirror FamilyAgent's birth-time wiring so FamilyTree.from_graph
    finds the (parent, child) edge with the parent_child marker."""
    for src, dst in ((parent_id, child_id), (child_id, parent_id)):
        ws.graph.upsert(Relationship(
            from_id=src,
            to_id=dst,
            affection=80.0,
            trust=85.0,
            last_interact_year=year,
            salience=3.0,
            history=[{
                "year": year,
                "kind": "parent_child",
                "delta_aff": 0.0,
                "delta_trust": 0.0,
                "summary": "parent-child bond formed at birth",
            }],
        ))


def _make_world_with_child(
    *,
    seed: int = 1,
    current_year: int = 2030,
    child_birth_year: int = 2025,
    child_id: str = "kid_a",
    child_name: str = "Kid A",
) -> WorldState:
    prot = Character(
        id="prot",
        name="Parent",
        birth_year=2000,
        is_protagonist=True,
        traits=TraitVector(),
    )
    child = Character(
        id=child_id,
        name=child_name,
        birth_year=child_birth_year,
        traits=TraitVector(),
    )
    ws = WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id="prot",
        characters={"prot": prot, child_id: child},
    )
    _wire_parent_child(ws, "prot", child_id, child_birth_year)
    return ws


def test_milestone_fires_on_each_target_age() -> None:
    """Walk a single child from age 4 -> 26 and confirm exactly four
    milestone events fire — one for each of {5, 13, 18, 25}."""
    ws = _make_world_with_child(child_birth_year=2020, current_year=2024)
    agent = ChildrenGrowthAgent()

    fired_ages: list[int] = []
    for age in range(4, 27):
        ws.current_year = 2020 + age
        events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
        for ev in events:
            assert ev.category == "family"
            assert ev.tags == ["milestone", "child"]
            assert ev.ripple_horizon == 1
            assert ev.impacts == {"mental_stability": 2.0}
            assert ev.involved == ["kid_a"]
            # Title encodes the age explicitly.
            assert str(age) in ev.title
            fired_ages.append(age)

    assert fired_ages == [5, 13, 18, 25]


def test_milestone_idempotent_across_repeated_ticks() -> None:
    """Replaying the same tick year must not re-emit the same milestone.
    A child sitting at age 13 for repeated ticks fires exactly once."""
    ws = _make_world_with_child(child_birth_year=2020, current_year=2033)
    agent = ChildrenGrowthAgent()

    # First tick at age 13: must fire.
    events_first = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert len(events_first) == 1
    assert events_first[0].title == "Kid A turned 13"

    # Same year, same agent — no re-emit.
    events_replay = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events_replay == []

    # Step forward to a non-milestone age: silence.
    ws.current_year = 2034  # age 14
    events_off = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events_off == []


def test_grandchild_does_not_fire_only_direct_children_do() -> None:
    """A grandchild is a descendant but NOT a direct child of the
    protagonist — children_of must skip it. Two direct children at
    milestone ages should both fire on the same tick."""
    ws = _make_world_with_child(child_birth_year=2005, current_year=2030)  # kid_a age 25
    # Add a second direct child of the protagonist, age 18.
    kid_b = Character(id="kid_b", name="Kid B", birth_year=2012, traits=TraitVector())
    ws.characters["kid_b"] = kid_b
    _wire_parent_child(ws, "prot", "kid_b", kid_b.birth_year)

    # Add a grandchild: kid_a -> grand. Age her at a milestone (5) too so
    # if the agent ever walked transitive descendants it would emit.
    grand = Character(id="grand", name="Grand", birth_year=2025, traits=TraitVector())
    ws.characters["grand"] = grand
    _wire_parent_child(ws, "kid_a", "grand", grand.birth_year)

    agent = ChildrenGrowthAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    titles = sorted(ev.title for ev in events)
    assert titles == ["Kid A turned 25", "Kid B turned 18"]
    # Grandchild's name must not appear anywhere.
    assert not any("Grand" in ev.title for ev in events)
    assert not any("grand" in ev.involved for ev in events)


def test_no_children_means_no_events() -> None:
    """A childless protagonist must produce zero events even at
    milestone-looking ages — the agent must not crash or emit
    self-referential garbage."""
    prot = Character(
        id="prot",
        name="Alone",
        birth_year=1995,
        is_protagonist=True,
        traits=TraitVector(),
    )
    ws = WorldState(
        seed=42,
        current_year=2008,  # protagonist age 13 — a red herring
        protagonist_id="prot",
        characters={"prot": prot},
    )
    agent = ChildrenGrowthAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events == []


# Phase 1 type-check stub — confirms Event payload shape is what the
# narrative + history layers downstream expect.
def test_event_payload_matches_spec() -> None:
    ws = _make_world_with_child(child_birth_year=2020, current_year=2025)  # age 5
    agent = ChildrenGrowthAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert len(events) == 1
    ev = events[0]
    assert isinstance(ev, Event)
    assert ev.year == 2025
    assert ev.category == "family"
    assert ev.title == "Kid A turned 5"
    assert ev.tags == ["milestone", "child"]
    assert ev.impacts == {"mental_stability": 2.0}
    assert ev.ripple_horizon == 1
    assert ev.involved == ["kid_a"]
