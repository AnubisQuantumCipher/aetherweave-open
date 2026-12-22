"""PetsAgent — companion animals: adoption, bonding, and pet death.

Each year the protagonist has a small chance of adopting a new pet
(gated on positive agreeableness, capped at four pets). Existing pets
age implicitly through ``current_year - adopted_year``; when age
exceeds the species lifespan from the YAML catalog, the pet dies and
the agent emits a ``category='family'`` Event tagged ``loss``. Bond
level drifts up over the years a pet stays alive, and the bonded pets
collectively shave a tiny amount off the protagonist's stress_load
each tick — companionship as a measurable health input.

Design contract:

  - Pure rules. All randomness routes through ``rng_factory("pets")``;
    catalog load is deterministic + cached.
  - No LLM. The agent never asks for flavor text — pet names come from
    the YAML catalog so the same seed picks the same pets.
  - Fail closed on catalog. A missing pets_catalog.yaml or malformed
    entry surfaces immediately at load time rather than silently
    handing the protagonist no adoption options.
"""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, Pet, WorldState

_DEFAULT_CATALOG_PATH = (
    catalog_path("pets_catalog.yaml")
)

# Per-year adoption probability when the gate is open. 2% is high enough
# that a long, agreeable life will pick up multiple companions but low
# enough that not every life ends up a menagerie.
_ADOPT_PROB_PER_YEAR: float = 0.02

# Hard cap so the bond-bonus stress relief can't spiral and so the
# protagonist's pet list stays narratively legible.
_MAX_PETS: int = 4

# Adoption is gated on at least baseline kindness toward animals. The
# TraitVector agreeableness axis runs roughly -2..+2; a positive value
# is "noticeably agreeable" and opens the gate.
_AGREEABLENESS_GATE: float = 0.0

# Bond drift per year a pet remains alive. Caps at 1.0 via the Pet
# model's Field constraint.
_BOND_DRIFT_PER_YEAR: float = 0.02

# Stress relief per bonded pet per tick. Bond_level scales the bonus so
# a fresh adoption barely helps and a deeply bonded companion helps
# meaningfully. Net cap stays bounded by _MAX_PETS so even four maxed
# pets shave only ~0.02 stress per tick.
_STRESS_RELIEF_PER_PET: float = 0.005


class PetSpecies(BaseModel):
    """One YAML entry. Validated on load."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    species: str
    lifespan_years: int = Field(ge=1, le=200)
    adoption_weight: float = Field(default=1.0, ge=0.0)
    default_names: list[str] = Field(default_factory=list, min_length=1)


@lru_cache(maxsize=4)
def load_pet_catalog(path: Path | None = None) -> tuple[PetSpecies, ...]:
    """Load + cache the pets catalog. Returns a tuple so the cache stays hashable.

    Raises FileNotFoundError if the file is missing; ValueError when an
    entry is malformed or carries a duplicate id (same defensive contract
    LegacyAgent uses for ribbons).
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "species" not in raw:
        raise ValueError(f"pets catalog at {p} missing 'species' top-level key")
    out: list[PetSpecies] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["species"]):
        sp = PetSpecies.model_validate(entry)
        if sp.id in seen:
            raise ValueError(f"duplicate pet species id '{sp.id}' at index {idx}")
        seen.add(sp.id)
        out.append(sp)
    if not out:
        raise ValueError(f"pets catalog at {p} has no species entries")
    return tuple(out)


class PetsAgent(AgentBase):
    """Owns adoption, bonding drift, and pet-death events.

    Tick order:
      1. Age existing pets via current_year - adopted_year; pets past
         their species lifespan die, emit a ``family`` Event with the
         ``loss`` tag, and are removed from the list.
      2. Drift bond_level up on surviving pets.
      3. Roll an adoption if the gate is open and the cap isn't hit.
      4. Apply per-pet stress relief from bonded companions.
    """

    name = "pets"

    def __init__(self, name: str | None = None, *, catalog_path: Path | None = None) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("pets")
        prot = world.protagonist()
        catalog = load_pet_catalog(self._catalog_path)

        events: list[Event] = []

        # Step 1: age + death. Build the survivor list in a single pass so
        # we never iterate a mutated container; lifespan lookups fall
        # through to a fallback when a save-loaded pet references a
        # species the current catalog no longer carries.
        survivors: list[Pet] = []
        lifespans = {sp.species: sp.lifespan_years for sp in catalog}
        for pet in prot.pets:
            age = year - pet.adopted_year
            lifespan = lifespans.get(pet.species, 12)
            if age > lifespan:
                events.append(Event(
                    year=year,
                    category="family",
                    title=f"Lost {pet.name}",
                    description=(
                        f"After {age} years together, {prot.name} said goodbye "
                        f"to {pet.name} the {pet.species}."
                    ),
                    impacts={"stress_load": 0.1},
                    tags=["loss", "pet"],
                    ripple_horizon=3, origin="agent:pets",
                ))
                continue
            survivors.append(pet)

        # Step 2: bond drift on survivors. Capped by Pet.bond_level's
        # Field(le=1.0) so we clamp manually before assignment.
        for pet in survivors:
            pet.bond_level = min(1.0, pet.bond_level + _BOND_DRIFT_PER_YEAR)

        # Step 3: roll a new adoption when the gate is open.
        gate_open = (
            prot.traits.agreeableness > _AGREEABLENESS_GATE
            and len(survivors) < _MAX_PETS
            and rng.random() < _ADOPT_PROB_PER_YEAR
        )
        if gate_open:
            survivors.append(self._adopt(prot.id, year, catalog, rng))

        # Assignment goes through validate_assignment on Character; the
        # rebuilt list is the only mutation point.
        prot.pets = survivors

        # Step 4: companionship stress relief. Scaled by bond so a fresh
        # pet helps only a little.
        if survivors:
            relief = sum(_STRESS_RELIEF_PER_PET * pet.bond_level for pet in survivors)
            prot.health.stress_load = max(0.0, prot.health.stress_load - relief)

        return events

    @staticmethod
    def _adopt(
        prot_id: str,
        year: int,
        catalog: tuple[PetSpecies, ...],
        rng: random.Random,
    ) -> Pet:
        """Pick a species (weighted) + name and mint a new Pet."""
        weights = [sp.adoption_weight for sp in catalog]
        species = rng.choices(catalog, weights=weights, k=1)[0]
        name = rng.choice(species.default_names)
        pet_id = f"pet_{prot_id}_{year}_{species.id}_{rng.randrange(1_000_000)}"
        return Pet(
            id=pet_id,
            species=species.species,
            name=name,
            adopted_year=year,
            bond_level=0.5,
        )


__all__ = ["PetsAgent", "PetSpecies", "load_pet_catalog"]
