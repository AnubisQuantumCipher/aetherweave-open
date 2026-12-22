"""TravelAgent unit tests.

Validates:
  - Locations catalog loads + contains at least 12 entries.
  - First tick populates ``world.locations`` if empty.
  - When a relocation fires, ``location_id`` changes and a
    ``category='decision'`` Event with the ``move`` tag is emitted.
  - High-openness protagonists relocate more often across a 50-seed
    sweep than low-openness baselines.
  - Stress bumps in the relocation year.
"""
from __future__ import annotations

from aetherweave.agents.travel_agent import (
    TravelAgent,
    load_locations_catalog,
)
from aetherweave.models import WorldState
from aetherweave.simulation import create_initial_world
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


# ----------------------------------------------------------------------
# Catalog
# ----------------------------------------------------------------------


def test_locations_catalog_loads_with_enough_entries() -> None:
    """The YAML catalog must load and carry at least 12 entries (audit spec)."""
    catalog = load_locations_catalog()
    assert len(catalog) >= 12
    # 'hometown' must be present so create_initial_world's default
    # location_id resolves to a registry entry.
    ids = {loc.id for loc in catalog}
    assert "hometown" in ids
    # Every score is normalized 0..1 by the pydantic model — sanity check.
    for loc in catalog:
        assert 0.0 <= loc.opportunity_score <= 1.0


def test_first_tick_populates_world_locations_if_empty() -> None:
    """A fresh WorldState has an empty locations dict; TravelAgent fills it."""
    ws = create_initial_world(seed=1234)
    assert ws.locations == {}
    agent = TravelAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert len(ws.locations) >= 12
    assert "hometown" in ws.locations


# ----------------------------------------------------------------------
# Relocation mechanics
# ----------------------------------------------------------------------


def _force_relocation(seed: int, year: int) -> tuple[WorldState, list]:
    """Drive the agent on a protagonist tuned to relocate fast.

    We crank openness + risk_tolerance to the trait ceiling so the
    probability lands well above the base rate, then sweep years until
    the dice land. Returns (world, events) on the first relocation tick.
    """
    ws = create_initial_world(seed=seed)
    prot = ws.protagonist()
    prot.traits.openness = 2.0
    prot.traits.risk_tolerance = 2.0
    agent = TravelAgent()
    # Walk forward up to 60 years; one of those ticks will roll under the
    # boosted probability for nearly every seed.
    events: list = []
    final_year = ws.current_year
    for year in range(ws.current_year, ws.current_year + 60):
        emitted = agent.tick(ws, year, _rng_factory(ws, year))
        if emitted:
            events = emitted
            final_year = year
            break
    return ws, events, final_year  # type: ignore[return-value]


def test_relocation_changes_location_id_and_emits_decision_event() -> None:
    """A forced-trait protagonist relocates within a reasonable horizon
    and the event carries the contract-required shape."""
    ws, events, _year = _force_relocation(seed=42, year=0)
    assert events, "expected at least one relocation event within 60 ticks"
    move_events = [
        ev for ev in events
        if ev.category == "decision" and "move" in ev.tags
    ]
    assert move_events, f"expected a decision/move event, got {events}"
    ev = move_events[0]
    # Spec: ripple_horizon=0 (move is fully resolved this year).
    assert ev.ripple_horizon == 0
    # Spec: title format "Relocated to {new_name}".
    assert ev.title.startswith("Relocated to ")
    # Protagonist's location_id moved off the default hometown.
    assert ws.protagonist().location_id != "hometown"


def test_relocation_year_bumps_stress() -> None:
    """The transition year applies a +0.15 stress hit."""
    ws = create_initial_world(seed=99)
    prot = ws.protagonist()
    prot.traits.openness = 2.0
    prot.traits.risk_tolerance = 2.0
    # Pin baseline stress at a known value so we can read the delta cleanly.
    prot.health.stress_load = 0.20
    agent = TravelAgent()
    for year in range(ws.current_year, ws.current_year + 60):
        before_stress = prot.health.stress_load
        emitted = agent.tick(ws, year, _rng_factory(ws, year))
        if emitted and any("move" in ev.tags for ev in emitted):
            after_stress = prot.health.stress_load
            # +0.15 modulo float rounding through the clamped setter.
            assert after_stress > before_stress
            assert abs((after_stress - before_stress) - 0.15) < 1e-6
            return
    raise AssertionError("expected a relocation within 60 ticks for seed=99")


# ----------------------------------------------------------------------
# Trait sensitivity — high-openness relocates more than low-openness
# ----------------------------------------------------------------------


def _count_relocations(seed_base: int, openness: float, *, sims: int, years: int) -> int:
    """Count how many of ``sims`` parallel runs see at least one relocation
    over ``years`` ticks, with openness pinned to the given value.
    """
    moved = 0
    for offset in range(sims):
        seed = seed_base + offset
        ws = create_initial_world(seed=seed)
        prot = ws.protagonist()
        prot.traits.openness = openness
        # Hold risk_tolerance neutral so openness is the variable under test.
        prot.traits.risk_tolerance = 0.0
        agent = TravelAgent()
        for year in range(ws.current_year, ws.current_year + years):
            emitted = agent.tick(ws, year, _rng_factory(ws, year))
            if emitted and any("move" in ev.tags for ev in emitted):
                moved += 1
                break
    return moved


def test_high_openness_relocates_more_often_than_low_openness() -> None:
    """Across 50 sims over 50 years, high-openness protagonists should
    rack up strictly more relocations than low-openness ones."""
    low = _count_relocations(seed_base=10_000, openness=-2.0, sims=50, years=50)
    high = _count_relocations(seed_base=10_000, openness=2.0, sims=50, years=50)
    assert high > low, (
        f"expected high-openness (got {high}) to exceed "
        f"low-openness (got {low}) relocations"
    )
