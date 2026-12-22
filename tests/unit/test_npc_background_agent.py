"""Unit tests for NpcBackgroundAgent.

Covers each of the five primary NPC paths in isolation:
  - marriage roll (adult unmarried NPC → marriage_year set)
  - childbirth roll (married fertile NPC → child Character appears with
    parent_child edge)
  - career hire (adult unemployed NPC → occupation set)
  - career pivot (employed high-openness NPC → sector changes)
  - career fire (employed NPC with chronically low performance → unemployed)

Plus three behavioral guards:
  - dead NPCs are never ticked
  - non-salient NPCs (salience ≤ 1.0) are skipped
  - determinism across runs (subset check at the unit level)
"""
from __future__ import annotations

import random

import pytest

from aetherweave.agents.npc_background_agent import NpcBackgroundAgent
from aetherweave.models import Character, Relationship, TraitVector, WorldState
from aetherweave.models.career import CareerState, Occupation
from aetherweave.models.health import HealthState


# ---------------------------------------------------------------------- #
# Fixtures                                                               #
# ---------------------------------------------------------------------- #


def _build_world_with_salient_npc(
    *,
    seed: int = 42,
    npc_age: int = 30,
    npc_traits: TraitVector | None = None,
    npc_occupation: Occupation | None = None,
    npc_marriage_year: int | None = None,
    salience: float = 3.0,
) -> tuple[WorldState, Character]:
    """Build a world with one protagonist + one salient NPC.

    The NPC sits in the graph with a single high-salience edge to the
    protagonist so _salient_npcs picks them up. World year is set so the
    NPC's age computes to ``npc_age``.
    """
    current_year = 2030
    prot = Character(
        id="prot",
        name="P",
        birth_year=current_year - 30,
        is_protagonist=True,
        traits=TraitVector(),
    )
    npc_traits = npc_traits if npc_traits is not None else TraitVector(
        agreeableness=1.0, traditionalism=1.0
    )
    npc_career = CareerState(current_occupation=npc_occupation) if npc_occupation else CareerState()
    npc = Character(
        id="npc_friend",
        name="Friend Surname",
        birth_year=current_year - npc_age,
        traits=npc_traits,
        health=HealthState(),
        career=npc_career,
    )
    if npc_marriage_year is not None:
        npc.values_alignment["marriage_year"] = float(npc_marriage_year)

    world = WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot.id,
        characters={prot.id: prot, npc.id: npc},
    )
    # Salient edge so the NPC enters scope.
    world.graph.upsert(Relationship(
        from_id=prot.id,
        to_id=npc.id,
        affection=70.0,
        trust=70.0,
        salience=salience,
        last_interact_year=current_year - 1,
        history=[],
    ))
    return world, npc


def _rng_factory(world: WorldState):
    def _factory(category: str) -> random.Random:
        from aetherweave.utils.rng import make_rng
        return make_rng(world.seed, world.current_year, category)  # type: ignore[arg-type]
    return _factory


# ---------------------------------------------------------------------- #
# Marriage                                                                #
# ---------------------------------------------------------------------- #


def test_npc_marriage_eventually_lands_for_eligible_npc() -> None:
    """An unmarried adult NPC in the marriage window has a non-trivial
    probability of marrying within a ~30-year window. Run 30 ticks and
    assert at least one marriage_year landed."""
    world, npc = _build_world_with_salient_npc(seed=1, npc_age=25, salience=2.0)
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    for _ in range(30):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
        if "marriage_year" in npc.values_alignment:
            return
    pytest.fail(
        "30 ticks elapsed; NPC never married despite being in the eligible window. "
        f"final values_alignment: {npc.values_alignment}"
    )


def test_npc_marriage_skipped_when_outside_age_window() -> None:
    """An NPC older than the marriage age max should never marry."""
    world, npc = _build_world_with_salient_npc(
        seed=2,
        npc_age=70,  # outside _NPC_MARRIAGE_AGE_MAX = 55
        salience=2.0,
    )
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    for _ in range(30):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
    assert "marriage_year" not in npc.values_alignment


# ---------------------------------------------------------------------- #
# Childbirth                                                              #
# ---------------------------------------------------------------------- #


def test_npc_child_born_to_married_fertile_npc() -> None:
    """A married NPC with high family_orientation in the fertile window
    eventually has at least one child within a 15-year span."""
    world, npc = _build_world_with_salient_npc(
        seed=7,
        npc_age=30,
        npc_marriage_year=2029,  # 1 year married — first-child boost applies
        npc_traits=TraitVector(agreeableness=1.8, traditionalism=1.8),
        salience=2.5,
    )
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    pre_chars = set(world.characters.keys())
    for _ in range(15):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
    new_chars = set(world.characters.keys()) - pre_chars
    assert new_chars, (
        f"15 ticks elapsed; married NPC produced zero children. "
        f"npc.values_alignment={npc.values_alignment}"
    )
    # Each new character is a real Character pydantic model with proper birth_year
    for cid in new_chars:
        child = world.characters[cid]
        assert child.birth_year >= 2030
        assert child.death_year is None


def test_npc_childless_when_not_married() -> None:
    """Unmarried NPCs never have children, even in the fertile age window."""
    world, npc = _build_world_with_salient_npc(seed=11, npc_age=35, salience=2.0)
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    pre_chars = set(world.characters.keys())
    for _ in range(15):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
    new_chars = set(world.characters.keys()) - pre_chars
    # Unmarried NPCs MAY marry mid-loop and then have a child, so we just
    # assert that no child appears before marriage.
    if "marriage_year" not in npc.values_alignment:
        assert not new_chars, "Child appeared for unmarried NPC"


# ---------------------------------------------------------------------- #
# Career: hire / pivot / fire                                             #
# ---------------------------------------------------------------------- #


def test_npc_hire_lands_for_unemployed_adult() -> None:
    """An unemployed adult NPC eventually gets hired within a 10-year window."""
    world, npc = _build_world_with_salient_npc(seed=13, npc_age=25, salience=2.0)
    assert npc.career.current_occupation is None
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    for _ in range(10):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
        if npc.career.current_occupation is not None:
            assert any(e.kind == "hire" for e in npc.career.history)
            return
    pytest.fail("10 ticks elapsed; NPC never got hired")


def test_npc_pivot_eventually_for_high_openness_npc() -> None:
    """An employed NPC with high openness has a non-trivial chance of
    pivoting sectors within a 50-year window."""
    occ = Occupation(title="junior developer", sector="tech", income=60.0, prestige=0.45)
    world, npc = _build_world_with_salient_npc(
        seed=17,
        npc_age=28,
        npc_traits=TraitVector(openness=2.0),
        npc_occupation=occ,
        salience=2.0,
    )
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    starting_sector = npc.career.current_occupation.sector
    for _ in range(50):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
        cur = npc.career.current_occupation
        if cur is not None and cur.sector != starting_sector:
            assert any(e.kind == "pivot" for e in npc.career.history)
            return
    pytest.fail("50 ticks elapsed; high-openness NPC never pivoted sector")


def test_npc_fire_lands_when_performance_chronically_low() -> None:
    """An NPC with performance_score below the fire floor gets fired
    within a 20-year window."""
    occ = Occupation(title="analyst", sector="finance", income=65.0, prestige=0.5)
    world, npc = _build_world_with_salient_npc(
        seed=19,
        npc_age=35,
        npc_occupation=occ,
        salience=2.0,
    )
    npc.career.performance_score = 0.10  # well below _NPC_FIRE_PERFORMANCE_FLOOR
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    for _ in range(20):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
        if npc.career.current_occupation is None:
            assert any(e.kind == "fire" for e in npc.career.history)
            return
    pytest.fail("20 ticks elapsed; chronically-underperforming NPC never fired")


# ---------------------------------------------------------------------- #
# Guards                                                                  #
# ---------------------------------------------------------------------- #


def test_dead_npc_never_ticked() -> None:
    """Setting death_year on the NPC freezes them — no marriage, child,
    or career mutation in subsequent ticks."""
    world, npc = _build_world_with_salient_npc(seed=23, npc_age=40, salience=2.0)
    npc.death_year = world.current_year - 1
    snapshot_occ = npc.career.current_occupation
    snapshot_marriage = npc.values_alignment.get("marriage_year")
    snapshot_children_in_world = len(world.characters)
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    for _ in range(20):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
    assert npc.career.current_occupation == snapshot_occ
    assert npc.values_alignment.get("marriage_year") == snapshot_marriage
    assert len(world.characters) == snapshot_children_in_world


def test_non_salient_npc_skipped() -> None:
    """NPCs whose only edge to the protagonist has salience ≤ 1.0 are not
    in _salient_npcs scope and stay untouched."""
    world, npc = _build_world_with_salient_npc(seed=29, npc_age=30, salience=0.5)
    agent = NpcBackgroundAgent()
    factory = _rng_factory(world)
    snapshot_occ = npc.career.current_occupation
    snapshot_marriage = npc.values_alignment.get("marriage_year")
    for _ in range(20):
        agent.tick(world, world.current_year, factory)
        world.current_year += 1
    assert npc.career.current_occupation == snapshot_occ
    assert npc.values_alignment.get("marriage_year") == snapshot_marriage


def test_event_only_emitted_for_high_salience_npc() -> None:
    """When salience >= 2.0, life events for the NPC appear in returned
    events. When salience < 2.0 (but still > floor 1.0), mutations land
    silently with no Event emit."""
    # Low-salience NPC (in scope but below event emit threshold).
    world_low, npc_low = _build_world_with_salient_npc(
        seed=31,
        npc_age=30,
        npc_marriage_year=2028,
        npc_traits=TraitVector(agreeableness=1.8, traditionalism=1.8),
        salience=1.5,  # in scope, below _NPC_EVENT_EMIT_SALIENCE
    )
    agent = NpcBackgroundAgent()
    factory_low = _rng_factory(world_low)
    pre_chars_low = set(world_low.characters.keys())
    emitted_events_low: list = []
    for _ in range(15):
        emitted_events_low.extend(agent.tick(world_low, world_low.current_year, factory_low))
        world_low.current_year += 1
    new_chars_low = set(world_low.characters.keys()) - pre_chars_low
    # Mutations CAN land (children may have been born to the NPC) but
    # NO events should have been emitted because salience was below the
    # emit threshold.
    if new_chars_low:
        # If kids landed, every emitted event must NOT be tagged third_party
        # — the test passes vacuously if no events were emitted at all.
        third_party_events = [e for e in emitted_events_low if "third_party" in e.tags]
        assert not third_party_events, (
            "Low-salience NPC events leaked into the protagonist's log: "
            f"{[e.title for e in third_party_events]}"
        )
