"""Unit tests for TUI screens and their pure helpers."""
from __future__ import annotations

from aetherweave.models import ActionIntent, Event, YearResult
from aetherweave.simulation import Director, create_initial_world


def test_screens_import():
    # Importing the package must not fail at module load (no Textual side
    # effects beyond class definition).
    from aetherweave.ui.screens import (
        DecisionScreen,
        PostmortemScreen,
        derive_accolades,
        derive_options,
        top_relationships,
    )

    assert DecisionScreen is not None
    assert PostmortemScreen is not None
    assert callable(derive_options)
    assert callable(derive_accolades)
    assert callable(top_relationships)


def test_derive_options_typical_state_returns_at_least_three():
    from aetherweave.ui.screens import derive_options

    world = create_initial_world(seed=1729)
    prot = world.protagonist()
    age = world.current_year - prot.birth_year

    options = derive_options(world, age)

    assert len(options) >= 3
    assert all(isinstance(o, ActionIntent) for o in options)
    # Last option is always the "Custom..." escape hatch (sentinel description).
    assert options[-1].category == "custom"


def test_derive_options_adult_includes_career_and_health():
    from aetherweave.ui.screens import derive_options

    world = create_initial_world(seed=1729)
    # Force protagonist into adulthood so the age-gated options fire.
    world.current_year = world.protagonist().birth_year + 40

    options = derive_options(world, age=40)
    cats = {o.category for o in options}
    assert "career" in cats
    assert "health" in cats


def test_derive_options_young_child_still_returns_min_three():
    from aetherweave.ui.screens import derive_options

    world = create_initial_world(seed=1729)
    # Age 5 should not surface career/risk/health gating; fallback social
    # entry keeps the menu at >= 3.
    options = derive_options(world, age=5)
    assert len(options) >= 3
    assert options[-1].category == "custom"


def test_derive_accolades_returns_two_to_four():
    from aetherweave.ui.screens import derive_accolades

    world = create_initial_world(seed=1729)
    director = Director(world)
    results: list[YearResult] = []
    # Run enough years to populate some real state (but not until death).
    for _ in range(10):
        res = director.run_year()
        results.append(res)
        if res.death_occurred:
            break

    accolades = derive_accolades(world, results, peak_vitality=88.0)
    assert 2 <= len(accolades) <= 4
    assert all(isinstance(a, str) and a for a in accolades)


def test_top_relationships_returns_distinct_peers_sorted():
    from aetherweave.ui.screens import top_relationships

    world = create_initial_world(seed=1729)
    rels = top_relationships(world, limit=3)

    assert 1 <= len(rels) <= 3
    # Sorted descending by affection.
    affections = [a for _, a in rels]
    assert affections == sorted(affections, reverse=True)
    # No duplicate names (one row per peer even though the graph is directed).
    names = [n for n, _ in rels]
    assert len(names) == len(set(names))


def test_cause_of_death_extracted_from_death_event():
    """Postmortem helper should surface the cause even if deltas don't carry it."""
    from aetherweave.ui.screens.postmortem import _cause_of_death

    death_event = Event(
        year=2080,
        category="health",
        title="Death by cardiac arrest",
        description="Cause: cardiac arrest.",
        impacts={"vitality": -100},
    )
    res = YearResult(
        year=2080,
        narrative="The end.",
        events=[death_event],
        deltas={},
        death_occurred=True,
    )
    cause = _cause_of_death([res])
    assert cause == "cardiac arrest"
