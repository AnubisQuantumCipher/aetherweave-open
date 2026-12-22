"""Unit tests for pre-simulated world history (synthesis #6)."""
from __future__ import annotations

import pytest

from aetherweave.models import TraitVector, WorldState
from aetherweave.simulation import create_initial_world
from aetherweave.simulation.prehistory import (
    DEFAULT_DEPTH_YEARS,
    apply_ancestral_heritability,
    generate_prehistory,
)


def test_generate_prehistory_structure() -> None:
    h = generate_prehistory(seed=42, birth_year=1995)
    assert h.founding_year == 1995 - DEFAULT_DEPTH_YEARS
    assert h.depth_years == DEFAULT_DEPTH_YEARS
    assert 4 <= len(h.figures) <= 10
    assert 3 <= len(h.events) <= 8
    # 4 grandparents (gen 2) + 4 great-grandparents (gen 3).
    assert len(h.ancestry) == 8
    assert len(h.grandparents()) == 4
    assert all(a.generation in (2, 3) for a in h.ancestry)


def test_figures_sorted_by_era_and_within_window() -> None:
    h = generate_prehistory(seed=7, birth_year=2000)
    years = [f.era_year for f in h.figures]
    assert years == sorted(years)
    for f in h.figures:
        assert h.founding_year <= f.era_year < 2000
        assert 0.0 <= f.notability <= 1.0
        assert f.deed


def test_events_sorted_and_in_window() -> None:
    h = generate_prehistory(seed=7, birth_year=2000)
    years = [e.year for e in h.events]
    assert years == sorted(years)
    for e in h.events:
        assert h.founding_year <= e.year < 2000
        assert e.title and e.description


def test_generation_is_deterministic() -> None:
    a = generate_prehistory(seed=123, birth_year=1990)
    b = generate_prehistory(seed=123, birth_year=1990)
    assert a.model_dump() == b.model_dump()


def test_different_seeds_differ() -> None:
    a = generate_prehistory(seed=1, birth_year=1990)
    b = generate_prehistory(seed=2, birth_year=1990)
    assert a.model_dump() != b.model_dump()


def test_heritability_nudge_is_bounded_and_directional() -> None:
    h = generate_prehistory(seed=42, birth_year=1995)
    # Construct a flat protagonist and nudge.
    t = TraitVector()
    apply_ancestral_heritability(t, h)
    grands = h.grandparents()
    for axis in type(t).model_fields:
        mean = sum(float(getattr(g.traits, axis)) for g in grands) / len(grands)
        val = float(getattr(t, axis))
        # Result lies between 0 (start) and the grandparent mean, and is
        # always within the trait band.
        assert -2.0 <= val <= 2.0
        lo, hi = sorted((0.0, mean))
        assert lo - 1e-9 <= val <= hi + 1e-9


def test_heritability_noop_without_grandparents() -> None:
    h = generate_prehistory(seed=1, birth_year=1990)
    # Strip grandparents → no-op.
    h.ancestry = [a for a in h.ancestry if a.generation != 2]
    t = TraitVector(openness=0.5)
    apply_ancestral_heritability(t, h)
    assert t.openness == 0.5


def test_old_blood_links_to_a_real_figure() -> None:
    # Find a seed that rolled old blood and validate the link integrity.
    found = False
    for seed in range(1, 60):
        h = generate_prehistory(seed=seed, birth_year=1995)
        notable = [a for a in h.ancestry if a.notable]
        if not notable:
            continue
        found = True
        assert h.lineage_notability > 0.0
        assert len(notable) == 1
        fig_ids = {f.id for f in h.figures}
        assert notable[0].linked_figure_id in fig_ids
        # lineage_notability matches the linked figure's notability.
        fig = next(f for f in h.figures if f.id == notable[0].linked_figure_id)
        assert h.lineage_notability == pytest.approx(fig.notability)
        break
    assert found, "no old-blood seed in [1, 60) — generation may be broken"


def test_create_initial_world_attaches_history_and_round_trips() -> None:
    w = create_initial_world(seed=42)
    assert w.world_history is not None
    assert len(w.world_history.figures) >= 4
    # Full world JSON round-trip preserves the history.
    loaded = WorldState.model_validate_json(w.model_dump_json())
    assert loaded.world_history is not None
    assert len(loaded.world_history.figures) == len(w.world_history.figures)
    assert len(loaded.world_history.ancestry) == len(w.world_history.ancestry)


def test_notable_lineage_seeds_reputation_edge() -> None:
    # Humble-origin seed: no reputation bump from lineage.
    for seed in range(1, 60):
        w = create_initial_world(seed=seed)
        if w.world_history.lineage_notability > 0.0:
            # Notable lineage → small positive social reputation seed.
            assert w.protagonist().reputation.social > 0.0
            return
    pytest.fail("no notable-lineage seed found in [1, 60)")
