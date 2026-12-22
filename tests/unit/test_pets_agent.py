"""PetsAgent unit tests.

Validates:
  - The YAML catalog loads with the expected shape (>=6 entries).
  - A high-agreeableness protagonist accumulates pets over a long horizon.
  - When a pet's age exceeds its species lifespan, a ``loss``-tagged
    ``family`` Event fires and the pet is removed from the list.
  - Bond_level drifts up over the years a pet stays alive (clamped at 1.0).
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.pets_agent import PetsAgent, load_pet_catalog
from aetherweave.models import Character, Pet, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector,
    current_year: int = 2000,
    birth_year: int = 1980,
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


def test_catalog_loads_with_at_least_six_species() -> None:
    """The shipped pets_catalog.yaml is non-empty and well-formed."""
    catalog = load_pet_catalog()
    assert len(catalog) >= 6
    species_ids = {sp.id for sp in catalog}
    # Spot-check the canonical companion species are present.
    assert {"dog", "cat"}.issubset(species_ids)
    for sp in catalog:
        assert sp.lifespan_years >= 1
        assert sp.default_names, f"{sp.id} must ship at least one default name"


def test_high_agreeableness_adopts_pets_over_time() -> None:
    """A kind protagonist running long enough across a small seed sweep
    should adopt at least one pet — the 2% per-year gate makes any single
    seed probabilistic, so we sweep.
    """
    adopted_any = False
    for seed in range(8):
        ws = _solo_world(seed=seed, traits=TraitVector(agreeableness=1.5))
        agent = PetsAgent()
        for offset in range(80):
            year = ws.current_year + offset
            agent.tick(ws, year, _rng_factory(ws, year))
        if ws.protagonist().pets:
            adopted_any = True
            break
    assert adopted_any, "expected at least one adoption across 8 seeds of 80 agreeable years"


def test_low_agreeableness_does_not_adopt() -> None:
    """The gate hinges on agreeableness > 0; a hostile protagonist
    should adopt zero pets no matter how many years pass.
    """
    ws = _solo_world(seed=99, traits=TraitVector(agreeableness=-1.5))
    agent = PetsAgent()
    for offset in range(100):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    assert ws.protagonist().pets == []


def test_pet_death_emits_loss_event_and_removes_from_list() -> None:
    """A pet seeded older than its species lifespan must die on the next
    tick, emit a family/loss event, and be removed from the list.
    """
    ws = _solo_world(seed=7, traits=TraitVector(agreeableness=1.0), current_year=2050)
    prot = ws.protagonist()
    # Hamster lifespan is 3 years in the catalog. Seed it 5 years old.
    prot.pets = [Pet(
        id="pet_old",
        species="hamster",
        name="Nibbles",
        adopted_year=2045,
        bond_level=0.8,
    )]
    agent = PetsAgent()
    events = agent.tick(ws, 2050, _rng_factory(ws, 2050))
    loss = [ev for ev in events if "loss" in ev.tags and "pet" in ev.tags]
    assert len(loss) == 1
    assert loss[0].category == "family"
    assert loss[0].title == "Lost Nibbles"
    assert loss[0].ripple_horizon == 3
    assert loss[0].impacts == {"stress_load": 0.1}
    assert ws.protagonist().pets == []


def test_bond_level_increases_over_time() -> None:
    """A pet that stays alive ticks bond up by _BOND_DRIFT_PER_YEAR each
    year, clamped at 1.0.
    """
    ws = _solo_world(seed=11, traits=TraitVector(agreeableness=1.0), current_year=2010)
    prot = ws.protagonist()
    prot.pets = [Pet(
        id="pet_steady",
        species="dog",
        name="Bandit",
        adopted_year=2010,
        bond_level=0.5,
    )]
    agent = PetsAgent()
    for offset in range(5):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    bond = ws.protagonist().pets[0].bond_level
    # 5 ticks at +0.02 = +0.10; floating-point allows a tiny epsilon.
    assert bond >= 0.59
    assert bond <= 1.0


def test_pet_count_capped_at_four() -> None:
    """The adoption cap holds even when the gate is wide open."""
    ws = _solo_world(seed=23, traits=TraitVector(agreeableness=2.0), current_year=2000)
    agent = PetsAgent()
    for offset in range(500):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
        assert len(ws.protagonist().pets) <= 4
