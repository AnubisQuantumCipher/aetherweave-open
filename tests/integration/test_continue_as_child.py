"""Integration: continue-as-child mode.

Validates:

  1. ``living_children_of_protagonist`` returns only direct, living
     children of the current protagonist (excludes dead kids, NPC
     non-children, the protagonist itself).
  2. ``continue_as_child`` refuses to swap when the protagonist is
     alive.
  3. After killing the protagonist via direct mutation and running
     ``continue_as_child``, the new world has the child as
     protagonist, the dead parent remains in ``characters`` with
     ``death_year`` set, and the ``event_log`` + ``macro_events`` are
     retained.
  4. The FamilyTree projection sees the swap-back lineage — the new
     protagonist's ``lineage_of`` includes the now-dead parent.
"""
from __future__ import annotations

import pytest

from aetherweave.agents import FamilyAgent
from aetherweave.models import (
    Character,
    FamilyTree,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.simulation import (
    continue_as_child,
    create_initial_world,
    default_director,
    living_children_of_protagonist,
)
from aetherweave.utils.rng import make_rng


def _seed_romantic_edge(ws: WorldState, year: int, partner_id: str) -> None:
    """Wire a strong romantic edge so FamilyAgent fires marriage + kids."""
    partner = Character(
        id=partner_id,
        name="Test Partner",
        birth_year=ws.protagonist().birth_year - 1,
        traits=TraitVector(agreeableness=0.5, traditionalism=0.5),
    )
    ws.characters[partner_id] = partner
    pid = ws.protagonist_id
    for src, dst in ((pid, partner_id), (partner_id, pid)):
        ws.graph.upsert(Relationship(
            from_id=src,
            to_id=dst,
            affection=78.0,
            trust=82.0,
            last_interact_year=year,
            salience=3.0,
            history=[{
                "year": year,
                "kind": "romantic_start",
                "delta_aff": 50.0,
                "delta_trust": 50.0,
                "summary": "began a relationship",
            }],
        ))


def _force_birth_a_child(ws: WorldState) -> str:
    """Drive a FamilyAgent tick loop until a child is born; return id.

    Deterministic-enough: we sweep ``family_orientation`` to its max
    (so per-year child probability ~0.18) and run 30 years through a
    rng_factory that mirrors the engine. With seed=7 + the trait
    crank below, a child reliably appears in well under 30 ticks.
    """
    prot = ws.protagonist()
    prot.traits.agreeableness = 1.5
    prot.traits.traditionalism = 1.5
    # Age into the fertile window first.
    ws.current_year = prot.birth_year + 25
    _seed_romantic_edge(ws, ws.current_year, partner_id="spouse_x")
    prot.values_alignment["marriage_year"] = float(ws.current_year)

    agent = FamilyAgent()
    for offset in range(30):
        year = ws.current_year + offset

        def _rng_factory(cat: str, _y=year):
            return make_rng(ws.seed, _y, cat)  # type: ignore[arg-type]

        events = agent.tick(ws, year, _rng_factory)
        for ev in events:
            if "birth" in ev.tags and ev.involved:
                # This synthetic agent sweep reaches the recorded birth year;
                # the child cannot exist in an earlier fictional year.
                ws.current_year = year
                return ev.involved[0]
    raise AssertionError("FamilyAgent did not birth a child in 30 ticks")


# ---------------------------------------------------------------------------
# Eligibility queries
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_living_children_excludes_non_children_and_dead_kids() -> None:
    ws = create_initial_world(seed=7)
    child_id = _force_birth_a_child(ws)
    kids = living_children_of_protagonist(ws)
    kid_ids = {c.id for c in kids}
    assert child_id in kid_ids

    # The seeded mother / father are NOT children of the protagonist.
    pid = ws.protagonist_id
    assert f"father_of_{pid}" not in kid_ids
    assert f"mother_of_{pid}" not in kid_ids

    # The protagonist is not a child of themselves.
    assert pid not in kid_ids

    # Kill the child and confirm they're filtered out.
    ws.characters[child_id].death_year = ws.current_year
    kids_after = living_children_of_protagonist(ws)
    assert all(c.id != child_id for c in kids_after)


# ---------------------------------------------------------------------------
# Refusal when protagonist still alive
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_continue_refuses_when_protagonist_alive() -> None:
    ws = create_initial_world(seed=7)
    child_id = _force_birth_a_child(ws)
    # Protagonist is still alive — must refuse.
    with pytest.raises(ValueError, match="still alive"):
        continue_as_child(ws, child_id)


# ---------------------------------------------------------------------------
# The main flow: age, kill, continue, verify
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_continue_as_child_preserves_world_and_swaps_protagonist() -> None:
    ws = create_initial_world(seed=7)
    child_id = _force_birth_a_child(ws)
    original_prot_id = ws.protagonist_id
    original_prot_name = ws.protagonist().name

    # Drop a synthetic macro event so we can prove macro_events carries.
    ws.macro_events.append({
        "year": ws.current_year,
        "kind": "recession",
        "duration_hint": 2,
        "mood_shift": -0.3,
    })
    # And note the event_log length so we can prove it's retained.
    event_log_len_before = len(ws.event_log)
    macro_count_before = len(ws.macro_events)
    char_count_before = len(ws.characters)

    # Kill the protagonist by direct mutation (the test contract — we
    # don't want to depend on the stochastic mortality fire).
    death_year = ws.current_year
    ws.characters[original_prot_id].death_year = death_year

    # Continue as the child.
    new_world = continue_as_child(ws, child_id)
    # Same object back — continue_as_child mutates + returns.
    assert new_world is ws

    # Protagonist has swapped.
    assert ws.protagonist_id == child_id
    new_prot = ws.protagonist()
    assert new_prot.id == child_id
    assert new_prot.is_protagonist is True

    # The dead parent is still in characters with death_year set.
    dead_parent = ws.characters[original_prot_id]
    assert dead_parent.death_year == death_year
    assert dead_parent.is_protagonist is False
    assert dead_parent.name == original_prot_name

    # Event log + macro events preserved (no truncation, no drop).
    assert len(ws.event_log) == event_log_len_before
    assert len(ws.macro_events) == macro_count_before
    assert len(ws.characters) == char_count_before

    # Relationship graph preserved — the parent-child edges still exist.
    assert ws.graph.get(original_prot_id, child_id) is not None
    assert ws.graph.get(child_id, original_prot_id) is not None

    # FamilyTree projection sees the kinship: lineage of the new
    # protagonist contains the dead parent.
    tree = FamilyTree.from_graph(
        ws.graph,
        include_id_convention=True,
        character_ids=ws.characters.keys(),
    )
    lineage = tree.lineage_of(child_id)
    assert original_prot_id in lineage


# ---------------------------------------------------------------------------
# Refusal on bogus inputs
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_continue_refuses_unknown_child_id() -> None:
    ws = create_initial_world(seed=7)
    # Birth a child so the world is in the same shape as the swap path; the
    # specific id isn't needed here — we test rejection of OTHER ids.
    _force_birth_a_child(ws)
    # Kill the protagonist first so the alive-check passes.
    ws.characters[ws.protagonist_id].death_year = ws.current_year
    # Unknown id is rejected.
    with pytest.raises(ValueError, match="not in world.characters"):
        continue_as_child(ws, "no_such_id_42")
    # An existing NPC who isn't a child is rejected.
    seeded_father = f"father_of_{ws.protagonist_id}"
    assert seeded_father in ws.characters
    with pytest.raises(ValueError, match="not a living child"):
        continue_as_child(ws, seeded_father)


# ---------------------------------------------------------------------------
# Post-swap simulation still runs
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_director_runs_a_year_after_continue() -> None:
    """End-to-end: after swapping protagonists, a fresh Director can
    still tick a year without crashing — proves the agent set works
    against the new protagonist."""
    ws = create_initial_world(seed=7)
    child_id = _force_birth_a_child(ws)
    ws.characters[ws.protagonist_id].death_year = ws.current_year
    continue_as_child(ws, child_id)
    director = default_director(ws)
    res = director.run_year()
    assert res.year == ws.current_year - 1  # engine advances after
    # YearResult still well-formed.
    assert "vitality" in res.deltas


@pytest.mark.integration
def test_future_child_is_not_an_eligible_heir():
    ws = create_initial_world(seed=7)
    child_id = _force_birth_a_child(ws)
    ws.characters[child_id].birth_year = ws.current_year + 1
    ws.protagonist().death_year = ws.current_year
    before = ws.model_dump_json()
    assert child_id not in {c.id for c in living_children_of_protagonist(ws)}
    with pytest.raises(ValueError, match="not a living child"):
        continue_as_child(ws, child_id)
    assert ws.model_dump_json() == before
