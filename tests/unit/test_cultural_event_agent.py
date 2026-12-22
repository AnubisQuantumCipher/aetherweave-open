"""CulturalEventAgent unit tests.

Validates:
  - The shipped data/cultural_events.yaml loads with >=12 well-formed
    entries spanning the (id, title, valence, tags, age_min, age_max)
    contract.
  - An extraverted+open protagonist eventually fires the catalog event
    across a long-enough horizon (probability gate is non-zero) and
    emitted Events carry the spec-mandated impacts / category / horizon.
  - A withdrawn, low-openness protagonist never fires — the trait gate
    clamps to zero so the base 15% rate is multiplied out.
  - Age filtering keeps a child away from adults-only entries; an
    out-of-band age yields no event when the catalog is narrow.
"""
from __future__ import annotations

from pathlib import Path

from aetherweave.agents.base import RngFactory
from aetherweave.agents.cultural_event_agent import (
    CulturalEventAgent,
    load_cultural_events,
)
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector,
    current_year: int = 2000,
    birth_year: int = 1970,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=traits,
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_catalog_loads_with_at_least_twelve_entries() -> None:
    """The shipped cultural_events.yaml is non-empty and well-formed."""
    catalog = load_cultural_events()
    assert len(catalog) >= 12
    ids = {spec.id for spec in catalog}
    assert len(ids) == len(catalog), "duplicate catalog ids snuck in"
    for spec in catalog:
        assert 0.2 <= spec.valence <= 0.6
        assert spec.tags, f"{spec.id} must ship at least one tag"
        assert spec.age_min <= spec.age_max
        assert spec.age_min >= 0
        assert spec.age_max <= 120


def test_high_openness_extraversion_fires_event_over_horizon() -> None:
    """An extraverted+open adult should hit the catalog at least once
    across a long-enough horizon. The 15% base rate with a saturated
    gate makes a fire over 200 years effectively certain (1 - 0.85^200).
    Emitted events must carry the spec-mandated category, ripple, and
    impacts bundle exactly.
    """
    ws = _solo_world(
        seed=1,
        traits=TraitVector(openness=2.0, extraversion=2.0),
        current_year=2000,
        birth_year=1970,
    )
    agent = CulturalEventAgent()
    fired = 0
    for offset in range(200):
        year = ws.current_year + offset
        events = agent.tick(ws, year, _rng_factory(ws, year))
        for ev in events:
            assert ev.category == "social"
            assert ev.ripple_horizon == 1
            assert ev.impacts == {"mental_stability": 1.5, "stress_load": -0.04}
            assert "cultural" in ev.tags
            fired += 1
    assert fired > 0, "expected at least one cultural event over 200 saturated years"


def test_low_openness_extraversion_never_fires() -> None:
    """When (openness + extraversion) / 4 + 0.5 clamps to 0, the gate
    zeroes the base rate. Zero events over a hundred-year span.
    """
    ws = _solo_world(
        seed=42,
        traits=TraitVector(openness=-2.0, extraversion=-2.0),
        current_year=2000,
        birth_year=1970,
    )
    agent = CulturalEventAgent()
    total = 0
    for offset in range(100):
        year = ws.current_year + offset
        total += len(agent.tick(ws, year, _rng_factory(ws, year)))
    assert total == 0, "withdrawn protagonist should never fire a cultural event"


def test_age_filter_blocks_out_of_band_entries(tmp_path: Path) -> None:
    """When the (age-filtered) catalog is empty, the agent must return
    [] even on a probability hit. We exercise this with a narrow catalog
    whose only entry brackets ages [80, 110] and a 5-year-old subject.
    """
    narrow = tmp_path / "narrow_cultural.yaml"
    narrow.write_text(
        "version: 1\n"
        "events:\n"
        "  - id: elder-symphony\n"
        "    title: Elder symphony\n"
        "    valence: 0.4\n"
        "    tags: [cultural, elder]\n"
        "    age_min: 80\n"
        "    age_max: 110\n"
    )
    # Child protagonist (age 5) with saturated gate — should never match.
    ws = _solo_world(
        seed=7,
        traits=TraitVector(openness=2.0, extraversion=2.0),
        current_year=2000,
        birth_year=1995,
    )
    agent = CulturalEventAgent(catalog_path=narrow)
    total = 0
    for offset in range(50):
        year = ws.current_year + offset
        # Stop before the child crosses into the catalog band.
        if (year - ws.protagonist().birth_year) >= 80:
            break
        total += len(agent.tick(ws, year, _rng_factory(ws, year)))
    assert total == 0, "age filter must block out-of-band entries even on a roll hit"
