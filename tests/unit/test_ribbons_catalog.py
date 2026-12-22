"""Ribbon catalog size + integrity tests.

Phase 3 expanded the postmortem ribbon catalog past the original 20-entry
baseline to span more BitLife-flavored archetypes (Academic, Hero, Lazy,
Globetrotter, Scandalous, Black Sheep, Survivor, Generational,
Long-Lived, etc.). Phase 4 widened it again to 40 entries to cover
Fertile, Cat Lady, Pet Whisperer, World Traveler, Soulmate, Loaded,
Mediocre, Unlucky, Heart of Gold, Late Career Bloomer, and Iron Will.
This module pins the floor at 40 so a future trim that accidentally
shrinks the catalog below the design target fails loudly. The existing
``test_legacy.py`` already covers per-ribbon predicate semantics; here
we only assert the catalog-level invariants: loads without raising, all
entries validate, ids are unique, count meets the floor.
"""
from __future__ import annotations

from aetherweave.agents.legacy import Ribbon, load_ribbon_catalog


def test_ribbon_catalog_loads_without_raising() -> None:
    """The YAML parses, every entry validates, the loader returns a tuple."""
    catalog = load_ribbon_catalog()
    assert isinstance(catalog, tuple)
    assert all(isinstance(r, Ribbon) for r in catalog)


def test_ribbon_catalog_has_at_least_40_entries() -> None:
    """Phase 4 floor: >=40 ribbons span the widened archetype matrix."""
    catalog = load_ribbon_catalog()
    assert len(catalog) >= 40, (
        f"expected >=40 ribbons after Phase 4 expansion, got {len(catalog)}"
    )


def test_ribbon_catalog_ids_are_unique() -> None:
    """The loader enforces this via a 'duplicate ribbon id' raise, but we
    assert the post-condition independently so a future loader-side bug
    that drops the dedupe check still trips this test."""
    catalog = load_ribbon_catalog()
    ids = [r.id for r in catalog]
    assert len(ids) == len(set(ids))
