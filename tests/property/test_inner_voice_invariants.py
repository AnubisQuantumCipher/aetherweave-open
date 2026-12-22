"""Property invariants for the Inner-Voice Council.

  i.   DERIVED + BOUNDED: every summoned voice has intensity in [0, 1], a
       known register, and a non-empty line — across a full life.

  ii.  PSYCHE MONOTONIC: the psyche tally is append-only (a voice's count
       never decreases tick-over-tick).

  iii. DETERMINISM: same seed → identical psyche ledger + identical
       council at every tick.
"""
from __future__ import annotations

import pytest

from aetherweave.agents.inner_voice import summon_council
from aetherweave.simulation import create_initial_world, default_director

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)
_REGISTERS = {"driven", "anxious", "wild", "warm", "withdrawn", "rooted", "haunted"}


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_voices_derived_and_bounded(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for _ in range(90):
        result = director.run_year()
        for v in summon_council(world):
            assert 0.0 <= v.intensity <= 1.0, f"seed={seed}: {v.voice_id}={v.intensity}"
            assert v.register in _REGISTERS, f"seed={seed}: bad register {v.register}"
            assert v.line and v.name and v.stance
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_psyche_monotonic(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    prev: dict[str, int] = {}
    for _ in range(90):
        result = director.run_year()
        psyche = world.protagonist().psyche
        for vid, count in psyche.items():
            assert count >= prev.get(vid, 0), (
                f"seed={seed} year={result.year}: psyche[{vid}] shrank "
                f"{prev.get(vid)} -> {count}"
            )
        prev = dict(psyche)
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_psyche_deterministic(seed: int) -> None:
    def run():
        world = create_initial_world(seed=seed)
        director = default_director(world)
        arc = []
        for _ in range(60):
            result = director.run_year()
            arc.append((
                dict(world.protagonist().psyche),
                tuple((v.voice_id, round(v.intensity, 4)) for v in summon_council(world)),
            ))
            if result.death_occurred:
                break
        return arc
    assert run() == run(), f"seed={seed}: inner-voice arc diverged"
