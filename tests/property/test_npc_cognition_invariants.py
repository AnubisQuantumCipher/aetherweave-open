"""Property invariants for generative-NPC cognition — Step 1.

  i.   BOUNDED: every read axis, read_confidence, and the consensus
       divergence stay in [0,1] across a full life.

  ii.  WELL-PLACED + CLOSED: reads only ever appear on NPC -> protagonist
       edges, and only carry the known axes — the agent can't smuggle a
       read onto the wrong edge or invent an axis.

  iii. DETERMINISM: same seed -> identical reads at every tick.
"""
from __future__ import annotations

import pytest

from aetherweave.agents.npc_cognition import READ_AXES, read_divergence
from aetherweave.simulation import create_initial_world, default_director

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)
_AXES = set(READ_AXES)


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_reads_bounded(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    pid = world.protagonist_id
    for _ in range(90):
        result = director.run_year()
        for rel in world.graph.edges.values():
            for axis, v in rel.read.items():
                assert 0.0 <= v <= 1.0, f"seed={seed}: read[{axis}]={v}"
            assert 0.0 <= rel.read_confidence <= 1.0
        assert 0.0 <= read_divergence(world) <= 1.0
        # The reputation nudge must keep reputation inside its bounds.
        rep = world.protagonist().reputation
        assert -1.0 <= rep.social <= 1.0 and -1.0 <= rep.professional <= 1.0
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_reads_only_on_npc_to_protagonist_edges(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    pid = world.protagonist_id
    for _ in range(60):
        result = director.run_year()
        for (a, b), rel in world.graph.edges.items():
            if not rel.read:
                continue
            # A read is the NPC's model of the PROTAGONIST — it can only
            # live on an edge pointing AT the protagonist, from someone else.
            assert b == pid and a != pid, f"seed={seed}: read on edge {(a, b)}"
            assert set(rel.read) == _AXES, f"seed={seed}: bad axes {set(rel.read)}"
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_reads_deterministic(seed: int) -> None:
    def run():
        world = create_initial_world(seed=seed)
        director = default_director(world)
        pid = world.protagonist_id
        arc = []
        for _ in range(50):
            result = director.run_year()
            snap = sorted(
                (a, tuple(round(rel.read.get(ax, 0.0), 6) for ax in READ_AXES))
                for (a, b), rel in world.graph.edges.items()
                if b == pid and rel.read
            )
            arc.append(snap)
            if result.death_occurred:
                break
        return arc
    assert run() == run(), f"seed={seed}: NPC-cognition arc diverged"
