"""Property invariants for Fog of Self — Pillar A.

  i.   BOUNDED: self_fog and every self_image axis stay in [0, 1] across a
       full life, and self_image only ever carries the known axes (the
       perception ledger never sprouts a leak).

  ii.  DERIVED-NOT-LEAKED: a blank self_image reads as zero fog; once the
       agent runs the keys are exactly the SELF_AXES (perception is a
       closed, named ledger — it can't smuggle arbitrary state).

  iii. DETERMINISM: same seed → identical self_image + self_fog at every
       tick.
"""
from __future__ import annotations

import pytest

from aetherweave.agents.fog_of_self import SELF_AXES, compute_self_fog
from aetherweave.simulation import create_initial_world, default_director

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)
_AXES = set(SELF_AXES)


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_fog_bounded(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for _ in range(90):
        result = director.run_year()
        prot = world.protagonist()
        fog = compute_self_fog(prot)
        assert 0.0 <= fog <= 1.0, f"seed={seed} year={result.year}: fog={fog}"
        for axis, v in prot.self_image.items():
            assert 0.0 <= v <= 1.0, f"seed={seed}: self_image[{axis}]={v}"
            assert axis in _AXES, f"seed={seed}: unknown self-image axis {axis}"
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_self_image_is_closed_ledger(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    # Before any tick: blank ledger, zero fog.
    assert compute_self_fog(world.protagonist()) == 0.0
    for _ in range(40):
        result = director.run_year()
        keys = set(world.protagonist().self_image)
        # Once populated, the ledger carries EXACTLY the named axes.
        assert keys in (set(), _AXES), f"seed={seed}: self_image keys={keys}"
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_fog_deterministic(seed: int) -> None:
    def run():
        world = create_initial_world(seed=seed)
        director = default_director(world)
        arc = []
        for _ in range(60):
            result = director.run_year()
            prot = world.protagonist()
            arc.append((
                {k: round(v, 6) for k, v in prot.self_image.items()},
                round(compute_self_fog(prot), 6),
            ))
            if result.death_occurred:
                break
        return arc
    assert run() == run(), f"seed={seed}: fog arc diverged"
