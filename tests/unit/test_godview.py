"""Unit tests for the god-view screen and its pure helpers.

Mirrors the contract style used by ``test_screens.py``: the screen
class must import cleanly, and the row-building / sorting helpers
must render a stub manifest without booting a Textual App.
"""
from __future__ import annotations

from typing import Any

from aetherweave.simulation import create_initial_world


def test_godview_screen_imports():
    """The GodViewScreen class loads without side effects."""
    from aetherweave.ui.screens import GodViewScreen, build_rows, derive_era, sort_rows

    assert GodViewScreen is not None
    assert callable(build_rows)
    assert callable(sort_rows)
    assert callable(derive_era)


def test_derive_era_buckets_years():
    """Era labels bucket by century; edge boundaries respected."""
    from aetherweave.ui.screens import derive_era

    assert derive_era(1880) == "Pre-1900"
    assert derive_era(1900) == "1900s"
    assert derive_era(1999) == "1900s"
    assert derive_era(2000) == "2000s"
    assert derive_era(2099) == "2000s"
    assert derive_era(2100) == "Future"


def test_build_rows_renders_stub_manifest_without_loader():
    """No loader → lifespan defaults to 0, dead is None, era derived."""
    from aetherweave.ui.screens import build_rows

    manifest: list[dict[str, Any]] = [
        {"id": "life_a", "seed": 1, "current_year": 1950, "protagonist": "Ada"},
        {"id": "life_b", "seed": 42, "current_year": 2080, "protagonist": "Bo"},
    ]
    rows = build_rows(manifest, world_loader=None)
    assert len(rows) == 2
    assert rows[0]["id"] == "life_a"
    assert rows[0]["era"] == "1900s"
    assert rows[0]["lifespan"] == 0
    assert rows[0]["dead"] is None
    assert rows[1]["era"] == "2000s"


def test_build_rows_uses_loader_when_provided():
    """Loader path computes real lifespan + dead flag from the snapshot."""
    from aetherweave.ui.screens import build_rows

    world = create_initial_world(seed=1729)
    # Force a known birth year span so lifespan is non-zero and deterministic.
    prot = world.protagonist()
    world.current_year = prot.birth_year + 17

    def loader(_lid: str):
        return world

    manifest = [{"id": "life_x", "seed": 1729, "current_year": world.current_year,
                 "protagonist": prot.name}]
    rows = build_rows(manifest, world_loader=loader)
    assert rows[0]["lifespan"] == 17
    # Default seeded protagonist is alive — dead flag should be False.
    assert rows[0]["dead"] is False


def test_build_rows_tolerates_loader_failure():
    """A corrupt save must not break the whole listing."""
    from aetherweave.ui.screens import build_rows

    def broken_loader(_lid: str):
        raise OSError("simulated read failure")

    manifest = [{"id": "broken", "seed": 0, "current_year": 2000, "protagonist": "?"}]
    rows = build_rows(manifest, world_loader=broken_loader)
    assert len(rows) == 1
    assert rows[0]["lifespan"] == 0
    assert rows[0]["dead"] is None


def test_sort_rows_by_lifespan_descending():
    from aetherweave.ui.screens import sort_rows

    rows = [
        {"id": "a", "seed": 1, "current_year": 2000, "lifespan": 30, "era": "2000s",
         "protagonist": "A", "dead": None},
        {"id": "b", "seed": 2, "current_year": 2000, "lifespan": 80, "era": "2000s",
         "protagonist": "B", "dead": None},
        {"id": "c", "seed": 3, "current_year": 2000, "lifespan": 55, "era": "2000s",
         "protagonist": "C", "dead": None},
    ]
    out = sort_rows(rows, "lifespan")
    assert [r["id"] for r in out] == ["b", "c", "a"]


def test_sort_rows_by_seed_descending():
    from aetherweave.ui.screens import sort_rows

    rows = [
        {"id": "a", "seed": 100, "current_year": 2000, "lifespan": 0, "era": "2000s",
         "protagonist": "A", "dead": None},
        {"id": "b", "seed": 5, "current_year": 2000, "lifespan": 0, "era": "2000s",
         "protagonist": "B", "dead": None},
    ]
    out = sort_rows(rows, "seed")
    assert [r["id"] for r in out] == ["a", "b"]


def test_sort_rows_by_era_ascending_by_year():
    from aetherweave.ui.screens import sort_rows

    rows = [
        {"id": "a", "seed": 1, "current_year": 2080, "lifespan": 0, "era": "2000s",
         "protagonist": "A", "dead": None},
        {"id": "b", "seed": 2, "current_year": 1920, "lifespan": 0, "era": "1900s",
         "protagonist": "B", "dead": None},
        {"id": "c", "seed": 3, "current_year": 2020, "lifespan": 0, "era": "2000s",
         "protagonist": "C", "dead": None},
    ]
    out = sort_rows(rows, "era")
    assert [r["id"] for r in out] == ["b", "c", "a"]


def test_sort_rows_unknown_key_falls_back_to_id():
    """Unknown keys must keep the table deterministic, not crash."""
    from aetherweave.ui.screens import sort_rows

    rows = [
        {"id": "z", "seed": 1, "current_year": 2000, "lifespan": 0, "era": "2000s",
         "protagonist": "Z", "dead": None},
        {"id": "a", "seed": 1, "current_year": 2000, "lifespan": 0, "era": "2000s",
         "protagonist": "A", "dead": None},
    ]
    out = sort_rows(rows, "not_a_key")
    assert [r["id"] for r in out] == ["a", "z"]


def test_postmortem_read_only_hides_continue_buttons():
    """Read-only postmortem must not expose the lineage-fork affordance."""
    from aetherweave.models import YearResult
    from aetherweave.ui.screens import PostmortemScreen

    world = create_initial_world(seed=1729)
    # Kill the protagonist so continue-buttons would normally appear.
    prot = world.protagonist()
    prot.death_year = world.current_year
    results: list[YearResult] = []

    pm = PostmortemScreen(
        world=world,
        results=results,
        peak_vitality=prot.health.vitality,
        read_only=True,
    )
    assert pm.read_only is True
    assert pm._continue_candidates == []
