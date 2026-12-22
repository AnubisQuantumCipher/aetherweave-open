"""Property invariants for the habituation ledger (synthesis #8).

  i.   NON-NEGATIVE + MONOTONIC: every habituation counter is >= 0 and never
       decreases tick-over-tick (the ledger is append-only — deeds done
       cannot be un-done, unlike karma which decays).

  ii.  KARMA-INDEPENDENCE: habituation is not karma. Even as karma decays
       toward zero across a life, the cruelty/violence/deceit counts only
       ever hold or grow.

  iii. DETERMINISM: same seed → identical final ledger.
"""
from __future__ import annotations

import pytest

from aetherweave.simulation import create_initial_world, default_director

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)
_AXES = ("cruelty", "kindness", "violence", "deceit", "courage", "diligence", "indulgence")


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_counters_nonneg_and_monotonic(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    prev: dict[str, int] = {}
    for _ in range(90):
        result = director.run_year()
        hab = world.protagonist().habituation
        for axis, count in hab.items():
            assert count >= 0, f"seed={seed} year={result.year} {axis}={count} negative"
            assert count >= prev.get(axis, 0), (
                f"seed={seed} year={result.year} {axis} shrank "
                f"{prev.get(axis)} -> {count}"
            )
        prev = dict(hab)
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_shadow_counts_only_grow_as_karma_moves(seed: int) -> None:
    """Karma decays/moves over a life; the shadow-deed counts never shrink.
    This pins the 'you can repent your karma but not un-rob the bank'
    contract."""
    world = create_initial_world(seed=seed)
    director = default_director(world)
    prev_shadow = 0
    for _ in range(90):
        result = director.run_year()
        hab = world.protagonist().habituation
        shadow = hab.get("cruelty", 0) + hab.get("violence", 0) + hab.get("deceit", 0)
        assert shadow >= prev_shadow, (
            f"seed={seed} year={result.year}: shadow deeds decreased "
            f"{prev_shadow} -> {shadow}"
        )
        prev_shadow = shadow
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_ledger_deterministic(seed: int) -> None:
    def run():
        world = create_initial_world(seed=seed)
        director = default_director(world)
        for _ in range(70):
            if director.run_year().death_occurred:
                break
        return dict(world.protagonist().habituation)
    assert run() == run(), f"seed={seed}: habituation ledger diverged"
