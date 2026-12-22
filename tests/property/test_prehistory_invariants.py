"""Property invariants for pre-simulated world history (synthesis #6).

  i.   STRUCTURAL: across seeds, founding_year math holds, every figure /
       event sits within the pre-birth window, ancestry is exactly the
       three-generation set, and notability is in band.

  ii.  REFERENTIAL: a notable ancestor always links to a figure that
       exists, and lineage_notability equals that figure's notability.

  iii. HERITABILITY BOUNDED: applying the ancestral nudge to any flat
       protagonist never pushes a trait out of [-2, 2].

  iv.  DETERMINISM + PERSISTENCE: regeneration is identical per seed, and
       the world (with history) survives a full JSON round-trip unchanged.
"""
from __future__ import annotations

import pytest

from aetherweave.models import TraitVector, WorldState
from aetherweave.simulation import create_initial_world
from aetherweave.simulation.prehistory import (
    apply_ancestral_heritability,
    generate_prehistory,
)

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_structure(seed: int) -> None:
    h = generate_prehistory(seed=seed, birth_year=1995)
    assert h.founding_year == 1995 - h.depth_years
    for f in h.figures:
        assert h.founding_year <= f.era_year < 1995
        assert 0.0 <= f.notability <= 1.0
    for e in h.events:
        assert h.founding_year <= e.year < 1995
    gens = sorted(a.generation for a in h.ancestry)
    assert gens == [2, 2, 2, 2, 3, 3, 3, 3]
    assert 0.0 <= h.lineage_notability <= 1.0


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_referential_integrity(seed: int) -> None:
    h = generate_prehistory(seed=seed, birth_year=1995)
    fig_ids = {f.id for f in h.figures}
    notable = [a for a in h.ancestry if a.notable]
    # At most one notable ancestor; if present it links to a real figure.
    assert len(notable) <= 1
    for a in notable:
        assert a.linked_figure_id in fig_ids
        fig = next(f for f in h.figures if f.id == a.linked_figure_id)
        assert h.lineage_notability == pytest.approx(fig.notability)
    if not notable:
        assert h.lineage_notability == 0.0


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_heritability_keeps_traits_in_band(seed: int) -> None:
    h = generate_prehistory(seed=seed, birth_year=1995)
    # Try extreme starting protagonists; the blend must stay in band.
    for start in (-2.0, 0.0, 2.0):
        t = TraitVector(**{axis: start for axis in type(TraitVector()).model_fields})
        apply_ancestral_heritability(t, h)
        for axis in type(t).model_fields:
            v = float(getattr(t, axis))
            assert -2.0 <= v <= 2.0, f"seed={seed} axis={axis}={v} out of band"


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_deterministic_and_round_trips(seed: int) -> None:
    a = generate_prehistory(seed=seed, birth_year=1995)
    b = generate_prehistory(seed=seed, birth_year=1995)
    assert a.model_dump() == b.model_dump()
    # Full world round-trip preserves history exactly.
    w = create_initial_world(seed=seed)
    loaded = WorldState.model_validate_json(w.model_dump_json())
    assert loaded.world_history.model_dump() == w.world_history.model_dump()
