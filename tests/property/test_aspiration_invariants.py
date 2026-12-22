"""Property invariants for the aspiration milestone subsystem.

Four invariants across six seeds and full life runs:

  i.   PROGRESS COHERENCE: for any milestone aspiration, progress always
       equals len(milestones_completed) / total_milestones, and
       milestones_completed is a subset of the template's milestone ids in
       catalog order.

  ii.  MONOTONIC COMPLETION: milestones_completed never shrinks
       tick-over-tick (append-only).

  iii. ACHIEVED IS STICKY + REWARD-BOUNDED: an achieved aspiration stays
       achieved at progress 1.0, and all trait axes remain within the
       [-2, 2] band (reward bumps are clamped).

  iv.  DETERMINISM: same seed → identical aspiration progress arc across
       two independent runs.
"""
from __future__ import annotations

import pytest

from aetherweave.agents.aspirations_agent import load_aspirations_catalog
from aetherweave.simulation import create_initial_world, default_director

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)
_TEMPLATES = {t.id: t for t in load_aspirations_catalog()}


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_progress_matches_completed_fraction(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for _ in range(90):
        result = director.run_year()
        for asp in world.protagonist().aspirations:
            tpl = _TEMPLATES.get(asp.id)
            if tpl is None or not tpl.milestones:
                continue
            total = len(tpl.milestones)
            expected = min(1.0, len(asp.milestones_completed) / total)
            assert asp.progress == pytest.approx(expected), (
                f"seed={seed} year={result.year} asp={asp.id}: progress "
                f"{asp.progress} != completed-fraction {expected}"
            )
            # milestones_completed is a prefix of the catalog milestone ids.
            catalog_ids = [m.id for m in tpl.milestones]
            assert asp.milestones_completed == catalog_ids[:len(asp.milestones_completed)], (
                f"seed={seed} asp={asp.id}: milestones_completed not an "
                f"in-order prefix: {asp.milestones_completed}"
            )
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_milestones_completed_monotonic(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    prev: dict[str, int] = {}
    for _ in range(90):
        result = director.run_year()
        for asp in world.protagonist().aspirations:
            cur = len(asp.milestones_completed)
            assert cur >= prev.get(asp.id, 0), (
                f"seed={seed} year={result.year} asp={asp.id}: "
                f"milestones_completed shrank {prev.get(asp.id)} -> {cur}"
            )
            prev[asp.id] = cur
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_achieved_sticky_and_traits_bounded(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    once_achieved: set[str] = set()
    for _ in range(90):
        result = director.run_year()
        prot = world.protagonist()
        for asp in prot.aspirations:
            if asp.achieved:
                once_achieved.add(asp.id)
                assert asp.progress == 1.0, (
                    f"seed={seed} asp={asp.id}: achieved but progress != 1.0"
                )
            else:
                assert asp.id not in once_achieved, (
                    f"seed={seed} asp={asp.id}: un-achieved after achieving"
                )
        # Reward-trait bumps must never push a trait out of band.
        for axis in type(prot.traits).model_fields:
            v = float(getattr(prot.traits, axis))
            assert -2.0 <= v <= 2.0, (
                f"seed={seed} year={result.year} trait {axis}={v} out of band"
            )
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_aspiration_arc_deterministic(seed: int) -> None:
    def run():
        world = create_initial_world(seed=seed)
        director = default_director(world)
        arc = []
        for _ in range(60):
            result = director.run_year()
            arc.append(tuple(
                (a.id, tuple(a.milestones_completed), a.achieved)
                for a in world.protagonist().aspirations
            ))
            if result.death_occurred:
                break
        return arc
    assert run() == run(), f"seed={seed}: aspiration arc diverged"
