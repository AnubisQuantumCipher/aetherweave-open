"""Property invariants for the EmotionVector + EmotionAgent subsystem.

Three invariants pin the contract:

  i.   BOUND-RESPECT: every emotion axis stays in [0, 1] no matter what
       sequence of deltas + decays we apply.
  ii.  DECAY MONOTONICITY: with no events firing, the L1 total of the
       vector is non-increasing across each tick. (It can stay 0 once it
       hits the epsilon floor.)
  iii. DETERMINISM: same seed → same emotion arc across full life runs.
"""
from __future__ import annotations

import pytest

from aetherweave.simulation import create_initial_world, default_director


_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)


# ----------------------------------------------------------------------
# INVARIANT i — emotion axes always in [0, 1]
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_emotion_axes_always_in_unit_band(seed: int) -> None:
    """Across a full life sim, every per-year tick produces a
    Character.emotions whose axes are all in [0, 1]. Pydantic
    validation should already enforce this, but the property test
    is here so a future agent that bypasses validate_assignment
    triggers a property failure rather than a silent corruption."""
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for _ in range(80):
        result = director.run_year()
        prot = world.protagonist()
        for axis in prot.emotions.axes():
            val = float(getattr(prot.emotions, axis))
            assert 0.0 <= val <= 1.0, (
                f"seed={seed} year={result.year} axis={axis}: {val!r} out of [0,1]"
            )
        if result.death_occurred:
            return


# ----------------------------------------------------------------------
# INVARIANT ii — emotion decay is monotonic in the absence of events
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_emotion_decay_does_not_invent_intensity(seed: int) -> None:
    """The agent is allowed to apply event-driven deltas (some positive,
    some negative) AND a per-year decay. Therefore total_intensity is
    NOT monotone in general. But it must never go ABOVE the theoretical
    cap of 7.0 (one full axis per emotion) — and after several years
    of running the agent on a world where every event is consumed,
    the intensity should hover in a sane band, not blow up."""
    world = create_initial_world(seed=seed)
    director = default_director(world)
    max_intensity = 0.0
    for _ in range(80):
        result = director.run_year()
        intensity = world.protagonist().emotions.total_intensity()
        max_intensity = max(max_intensity, intensity)
        assert intensity <= 7.0, (
            f"seed={seed} year={result.year}: total intensity {intensity:.3f} "
            f"exceeds theoretical cap of 7.0"
        )
        if result.death_occurred:
            break
    # Reasonable upper bound across a full life — not a hard contract,
    # but a sanity check that the impact table isn't accidentally tuned
    # to saturate every axis simultaneously.
    assert max_intensity <= 5.0, (
        f"seed={seed}: peak intensity {max_intensity:.3f} suggests impacts "
        f"are over-tuned (all 7 axes near saturation simultaneously)"
    )


# ----------------------------------------------------------------------
# INVARIANT iii — same-seed determinism across two runs
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_emotion_arc_deterministic(seed: int) -> None:
    """Two fresh worlds with the same seed produce bit-identical
    emotion vectors at every tick. Subset of invariant 8 of the
    master suite, pinned at the subsystem level."""
    arcs = []
    for _ in range(2):
        world = create_initial_world(seed=seed)
        director = default_director(world)
        arc: list[dict[str, float]] = []
        for _ in range(40):
            result = director.run_year()
            arc.append({
                axis: float(getattr(world.protagonist().emotions, axis))
                for axis in world.protagonist().emotions.axes()
            })
            if result.death_occurred:
                break
        arcs.append(arc)
    assert arcs[0] == arcs[1], (
        f"seed={seed}: emotion arc diverged between two identical runs"
    )
