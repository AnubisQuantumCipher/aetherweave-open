"""Property invariants for the Clock subsystem (F2)."""
from __future__ import annotations

import pytest

from aetherweave.simulation import create_initial_world, default_director

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_clocks_bounded_and_counting_down(seed: int) -> None:
    """Every active clock has 0 <= current <= max, a valid critical
    threshold, and (within a single clock's life) only ever ticks down."""
    world = create_initial_world(seed=seed)
    director = default_director(world)
    prev: dict[str, int] = {}
    for _ in range(110):
        result = director.run_year()
        seen = set()
        for c in world.active_clocks:
            seen.add(c.id)
            assert 0 <= c.current <= c.max
            assert 0 <= c.critical_threshold <= c.max
            if c.id in prev:
                assert c.current <= prev[c.id], (
                    f"seed={seed} year={result.year}: clock {c.id} ticked UP "
                    f"{prev[c.id]} -> {c.current}"
                )
            prev[c.id] = c.current
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_no_clock_outlives_zero(seed: int) -> None:
    """A clock that reaches 0 is removed the same tick (resolved) — no
    active clock is ever sitting at current 0."""
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for _ in range(110):
        result = director.run_year()
        for c in world.active_clocks:
            assert c.current >= 1, (
                f"seed={seed} year={result.year}: clock {c.id} at 0 not removed"
            )
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_clocks_deterministic(seed: int) -> None:
    def run():
        world = create_initial_world(seed=seed)
        director = default_director(world)
        arc = []
        for _ in range(80):
            result = director.run_year()
            arc.append(tuple((c.source, c.current) for c in world.active_clocks))
            if result.death_occurred:
                break
        return arc
    assert run() == run(), f"seed={seed}: clock arc diverged"
