"""CareerCatalogExpansionAgent — ships the occupations catalog as data.

Phase B-era placeholder. The agent exists so the YAML catalog at
``data/occupations_catalog.yaml`` is wired alongside a real AgentBase
subclass and validated at load time; future career-rule expansion will
consume the catalog directly. Until then ``tick()`` is a deterministic
no-op so the Director can register the agent without perturbing any
existing event stream.

Design contract:

  - Pure data. The catalog is the entire deliverable; the agent is the
    docking ring.
  - Fail closed on catalog. A missing occupations_catalog.yaml or a
    malformed entry surfaces immediately at first tick rather than
    silently shipping an empty catalog to downstream consumers.
  - Determinism. ``rng_factory("career_catalog")`` is reserved at the
    top of every tick so a future rule path can pull jitter without
    breaking replays.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

_DEFAULT_CATALOG_PATH = (
    catalog_path("occupations_catalog.yaml")
)

# Income guardrails mirror the YAML header contract: 30k floor (entry
# wages even in lower-paid sectors clear $30k median) and 300k ceiling
# (specialist-MD / senior-partner tier). Prestige is unit-interval.
_INCOME_FLOOR: int = 30_000
_INCOME_CEILING: int = 300_000


class Occupation(BaseModel):
    """One YAML entry. Validated on load."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    title: str
    sector: str
    income: int = Field(ge=_INCOME_FLOOR, le=_INCOME_CEILING)
    prestige: float = Field(ge=0.0, le=1.0)


@lru_cache(maxsize=4)
def load_occupation_catalog(path: Path | None = None) -> tuple[Occupation, ...]:
    """Load + cache the occupations catalog. Returns a tuple so the cache stays hashable.

    Raises FileNotFoundError when the file is missing; ValueError when an
    entry is malformed or carries a duplicate id (same defensive contract
    PetsAgent uses for species).
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "occupations" not in raw:
        raise ValueError(f"occupations catalog at {p} missing 'occupations' top-level key")
    out: list[Occupation] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["occupations"]):
        occ = Occupation.model_validate(entry)
        if occ.id in seen:
            raise ValueError(f"duplicate occupation id '{occ.id}' at index {idx}")
        seen.add(occ.id)
        out.append(occ)
    if not out:
        raise ValueError(f"occupations catalog at {p} has no occupation entries")
    return tuple(out)


class CareerCatalogExpansionAgent(AgentBase):
    """Owns the occupations catalog and reserves a deterministic RNG stream.

    Placeholder until a richer career-rule expansion consumes the
    catalog. ``tick()`` returns ``[]`` unconditionally; the first call
    triggers catalog validation through the lru_cached loader so a
    malformed YAML fails the run early rather than at downstream use.
    """

    name = "career_catalog"

    def __init__(self, name: str | None = None, *, catalog_path: Path | None = None) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        # Reserve the deterministic stream up front so a future rule
        # path can pull from it without shifting downstream agent seeds.
        rng_factory("career_catalog")
        # Validate the catalog at first tick (lru_cache memoizes after).
        load_occupation_catalog(self._catalog_path)
        return []


__all__ = ["CareerCatalogExpansionAgent", "Occupation", "load_occupation_catalog"]
