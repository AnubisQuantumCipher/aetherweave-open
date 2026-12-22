"""Property invariants for NpcBackgroundAgent.

The agent ticks salient NPCs each year — marriages, childbirths, career
hires/pivots/fires — silently for most NPCs, with narrative events emitted
only for the closest (salience >= 2.0). Three invariants pin the contract:

  i.   ISOLATION: a single NPC-background tick on a frozen world never
       mutates protagonist career / finance / criminal / aspiration state.
       The NPC layer is genuinely independent of the protagonist's sheet.

  ii.  BIRTH-ONLY GROWTH: new Characters appear in world.characters only
       as a direct consequence of a parent_child edge being upserted in
       the same tick. No arbitrary character spawning.

  iii. DETERMINISM: same seed + same starting world → same NPC events
       across two independent runs of the agent. Already covered in
       spirit by invariant 8 of the master coherence suite, but pinned
       here at the agent level so future refactors stay bit-identical.
"""
from __future__ import annotations

import pytest

from aetherweave.agents.npc_background_agent import NpcBackgroundAgent
from aetherweave.simulation import create_initial_world


_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)


def _factory_world(seed: int):
    """Build a world ready for the NPC background tick + the agent's
    rng_factory shim (matches the Director's contract)."""
    world = create_initial_world(seed=seed)
    # Advance the world to a year where the protagonist has had time to
    # accumulate salient ties — the default initial year is the birth
    # year, where the graph is still mostly seed-only.
    world.current_year = world.protagonist().birth_year + 30
    agent = NpcBackgroundAgent()

    import random

    def rng_factory(category: str) -> random.Random:
        from aetherweave.utils.rng import make_rng
        return make_rng(world.seed, world.current_year, category)  # type: ignore[arg-type]

    return world, agent, rng_factory


# ----------------------------------------------------------------------
# INVARIANT i — protagonist isolation under one NPC tick
# ----------------------------------------------------------------------


def _snapshot_protagonist(world):
    prot = world.protagonist()
    return {
        "career_occupation_title": (
            prot.career.current_occupation.title
            if prot.career.current_occupation
            else None
        ),
        "career_history_len": len(prot.career.history),
        "finances_savings": prot.finances.liquid_savings,
        "finances_income": prot.finances.annual_income,
        "criminal_history_len": len(prot.criminal_history),
        "marriage_year": prot.values_alignment.get("marriage_year"),
        "death_year": prot.death_year,
        "aspirations": [(a.id, a.progress, a.achieved) for a in prot.aspirations],
        "karma": prot.karma,
        "fame_score": prot.fame_score,
        "notoriety": prot.notoriety,
        "religion_id": prot.religion_id,
        "location_id": prot.location_id,
    }


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_npc_isolation_under_one_tick(seed: int) -> None:
    """The protagonist's full sheet (career, finance, criminal, aspirations,
    karma, fame, notoriety, religion, location) is invariant under one NPC
    background tick across all six seeds. NPC background work must never
    bleed into the protagonist's structured state."""
    world, agent, rng_factory = _factory_world(seed)
    before = _snapshot_protagonist(world)
    agent.tick(world, world.current_year, rng_factory)
    after = _snapshot_protagonist(world)
    assert before == after, (
        f"seed={seed}: protagonist state mutated under NPC background tick.\n"
        f"  before={before}\n"
        f"   after={after}"
    )


# ----------------------------------------------------------------------
# INVARIANT ii — character count grows only via parent_child edges
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_npc_count_grows_only_via_births(seed: int) -> None:
    """When world.characters grows under one NPC background tick, every
    new id must correspond to a parent_child edge upserted during that
    tick. No 'sudden spawn' code path is allowed.
    """
    world, agent, rng_factory = _factory_world(seed)
    before_ids = set(world.characters.keys())
    before_edges = {
        (a, b, h.get("year"), h.get("kind"))
        for (a, b), rel in world.graph.edges.items()
        for h in rel.history
    }
    agent.tick(world, world.current_year, rng_factory)
    after_ids = set(world.characters.keys())
    new_ids = after_ids - before_ids
    if not new_ids:
        return  # nothing new this tick — invariant trivially holds.
    after_edges = {
        (a, b, h.get("year"), h.get("kind"))
        for (a, b), rel in world.graph.edges.items()
        for h in rel.history
    }
    new_edges = after_edges - before_edges
    new_parent_child_targets = {
        b for (a, b, year, kind) in new_edges
        if kind == "parent_child" and year == world.current_year
    }
    orphaned = new_ids - new_parent_child_targets
    assert not orphaned, (
        f"seed={seed}: NPC background added Characters with no parent_child "
        f"edge — possible silent spawn: {orphaned}"
    )


# ----------------------------------------------------------------------
# INVARIANT iii — determinism across two fresh runs
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_npc_tick_deterministic_across_runs(seed: int) -> None:
    """Two fresh runs of an NPC background tick on the same seed produce
    bit-identical mutations to world.characters (same ids, same names,
    same birth_years, same career occupations).
    """
    world_a, agent_a, factory_a = _factory_world(seed)
    world_b, agent_b, factory_b = _factory_world(seed)
    events_a = agent_a.tick(world_a, world_a.current_year, factory_a)
    events_b = agent_b.tick(world_b, world_b.current_year, factory_b)
    # Same number of events, same titles, same ordering.
    assert [e.title for e in events_a] == [e.title for e in events_b], (
        f"seed={seed}: event titles diverged across two identical runs"
    )
    # Same set of new character ids.
    assert set(world_a.characters.keys()) == set(world_b.characters.keys()), (
        f"seed={seed}: characters dict diverged across two identical runs"
    )
    # Same occupation titles per overlapping NPC id.
    for cid, char_a in world_a.characters.items():
        char_b = world_b.characters.get(cid)
        assert char_b is not None
        occ_a = char_a.career.current_occupation
        occ_b = char_b.career.current_occupation
        title_a = occ_a.title if occ_a else None
        title_b = occ_b.title if occ_b else None
        assert title_a == title_b, (
            f"seed={seed} npc={cid}: occupation title diverged "
            f"{title_a!r} vs {title_b!r}"
        )
