"""HobbiesAgent unit tests.

Validates:
  - The YAML catalog loads with at least 10 entries.
  - A high-openness protagonist picks up at least one hobby over a long
    horizon and never exceeds the 3-hobby cap.
  - A closed-minded (openness <= 0) protagonist picks up zero hobbies.
  - Existing hobbies see years_practiced increment, engagement_level
    decay, and stress_load shaved on every tick.
  - The 3-hobby cap holds even when the gate is wide open.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.hobbies_agent import HobbiesAgent, load_hobby_catalog
from aetherweave.models import Character, Hobby, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector,
    current_year: int = 2000,
    birth_year: int = 1980,
    initial_stress: float = 0.5,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=traits,
    )
    prot.health.stress_load = initial_stress
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_catalog_loads_with_at_least_ten_entries() -> None:
    """The shipped hobbies_catalog.yaml is non-empty and well-formed."""
    catalog = load_hobby_catalog()
    assert len(catalog) >= 10
    ids = {tpl.id for tpl in catalog}
    assert len(ids) == len(catalog), "hobby ids must be unique"
    for tpl in catalog:
        assert 0.0 <= tpl.stress_relief <= 0.05
        assert tpl.trait_affinity, f"{tpl.id} must declare a trait_affinity"


def test_high_openness_picks_hobbies_under_cap() -> None:
    """An open-minded adult running long enough across a small seed
    sweep should accumulate hobbies. The 3% gate is probabilistic per
    seed, so we sweep. The cap holds throughout.
    """
    picked_any = False
    for seed in range(8):
        ws = _solo_world(
            seed=seed,
            traits=TraitVector(openness=1.5, neuroticism=-0.5),
            birth_year=1980,
            current_year=1990,  # start age 10, comfortably past the 8 gate
        )
        agent = HobbiesAgent()
        for offset in range(80):
            year = ws.current_year + offset
            agent.tick(ws, year, _rng_factory(ws, year))
            assert len(ws.protagonist().hobbies) <= 3
        if ws.protagonist().hobbies:
            picked_any = True
            break
    assert picked_any, "expected at least one pickup across 8 seeds of 80 open years"


def test_closed_minded_picks_no_hobbies() -> None:
    """The pickup gate hinges on openness > 0; a closed-minded
    protagonist should never pick up a hobby no matter how many years
    pass.
    """
    ws = _solo_world(seed=99, traits=TraitVector(openness=-1.5), current_year=1990)
    agent = HobbiesAgent()
    for offset in range(100):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    assert ws.protagonist().hobbies == []


def test_existing_hobby_ages_decays_and_reduces_stress() -> None:
    """A seeded hobby should: (a) increment years_practiced per tick,
    (b) decay engagement_level scaled by neuroticism_factor, and
    (c) shave stress_load by stress_relief * engagement_level.
    """
    ws = _solo_world(
        seed=7,
        traits=TraitVector(openness=-1.0, neuroticism=1.0),  # closed: no pickup, anxious: faster decay
        birth_year=1980,
        current_year=2010,
        initial_stress=0.8,
    )
    prot = ws.protagonist()
    # Seed a known hobby. "music" sits at stress_relief=0.05 in the
    # catalog, the largest available.
    prot.hobbies = [Hobby(
        id="music",
        name="Music",
        engagement_level=0.6,
        years_practiced=0,
    )]
    agent = HobbiesAgent()
    initial_stress = prot.health.stress_load
    agent.tick(ws, 2010, _rng_factory(ws, 2010))
    hobby = ws.protagonist().hobbies[0]
    # years_practiced incremented
    assert hobby.years_practiced == 1
    # engagement_level decayed. neuroticism=1.0 -> factor=0.75, decay=0.015
    assert hobby.engagement_level < 0.6
    assert hobby.engagement_level == max(0.0, 0.6 - 0.02 * 0.75)
    # stress_load reduced by stress_relief * engagement_level (before decay
    # was applied is wrong — relief uses the post-decay engagement).
    expected_relief = 0.05 * hobby.engagement_level
    assert ws.protagonist().health.stress_load == max(0.0, initial_stress - expected_relief)


def test_engagement_floors_at_zero_under_chronic_neuroticism() -> None:
    """Neuroticism = +2 gives factor=1.0, decay=0.02 per tick. A fresh
    0.6 engagement bleeds to 0.0 inside ~30 ticks and stays there.
    """
    ws = _solo_world(
        seed=42,
        traits=TraitVector(openness=-2.0, neuroticism=2.0),  # never pick up new
        birth_year=1980,
        current_year=2010,
    )
    prot = ws.protagonist()
    prot.hobbies = [Hobby(id="chess", name="Chess", engagement_level=0.6, years_practiced=0)]
    agent = HobbiesAgent()
    for offset in range(60):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    h = ws.protagonist().hobbies[0]
    assert h.engagement_level == 0.0
    assert h.years_practiced == 60


def test_pickup_blocked_under_age_eight() -> None:
    """A 6-year-old with maxed openness still picks up zero hobbies
    because the age gate fires first.
    """
    ws = _solo_world(
        seed=3,
        traits=TraitVector(openness=2.0, neuroticism=-2.0),
        birth_year=2000,
        current_year=2001,  # age 1
    )
    agent = HobbiesAgent()
    # Run from age 1 to age 7 inclusive (7 ticks, all under the gate).
    for offset in range(7):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    assert ws.protagonist().hobbies == []
