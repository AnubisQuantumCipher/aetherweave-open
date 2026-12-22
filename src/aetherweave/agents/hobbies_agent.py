"""HobbiesAgent — recreational pursuits with trait-weighted pickup + decay.

Each tick from age 8 onward the protagonist has a small chance of picking
up a NEW hobby, gated on positive openness and a 3-hobby cap. Selection
is weighted by trait_affinity — a curious, open person trends toward
painting and music; a conscientious one toward woodworking and chess.

Existing hobbies age year over year: years_practiced increments,
engagement_level slowly decays (faster for neurotic protagonists), and
each active hobby shaves a small amount off stress_load proportional to
its current engagement. Drop a hobby that drains to zero engagement is
out of scope for Phase B — engagement is allowed to floor at 0.0 and the
hobby stays on the sheet as a "lapsed" pursuit.

Design contract:

  - Pure rules. All randomness routes through ``rng_factory("hobbies")``;
    catalog load is deterministic + cached.
  - No LLM. Hobby names come from the YAML catalog so the same seed
    picks the same hobbies in the same order.
  - Fail closed on catalog. A missing or malformed hobbies_catalog.yaml
    surfaces immediately at load time.
"""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, Hobby, TraitVector, WorldState

_DEFAULT_CATALOG_PATH = (
    catalog_path("hobbies_catalog.yaml")
)

# Earliest age the agent will roll a pickup. Younger than this and
# hobbies are coded as play / not yet self-directed pursuits.
_PICKUP_AGE: int = 8

# Per-year pickup probability when the gate is open.
_PICKUP_PROB_PER_YEAR: float = 0.03

# Hard cap so the stress-relief bonus can't spiral and the hobby list
# stays narratively legible.
_MAX_HOBBIES: int = 3

# Openness floor opening the pickup gate. The TraitVector openness axis
# runs -2..+2; any positive value indicates a person interested in new
# pursuits.
_OPENNESS_GATE: float = 0.0

# Base decay applied to engagement_level each tick, multiplied by the
# protagonist's neuroticism_factor (a normalized projection of the
# neuroticism axis into [0, 1]).
_BASE_ENGAGEMENT_DECAY: float = 0.02

# Starting engagement when a new hobby is picked up. Mid-high — a fresh
# hobby is interesting but not yet a passion.
_FRESH_ENGAGEMENT: float = 0.6

# Trait axes a hobby template may target. Validated on load so a YAML
# typo fails closed instead of silently never matching.
_TRAIT_AXES: frozenset[str] = frozenset({
    "openness", "conscientiousness", "extraversion", "agreeableness",
    "neuroticism", "ambition", "risk_tolerance", "traditionalism", "curiosity",
})


class HobbyTemplate(BaseModel):
    """One YAML entry. Catalog-only metadata that doesn't belong on the
    persisted Hobby model.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    name: str
    skill_tag: str
    trait_affinity: str
    stress_relief: float = Field(ge=0.0, le=0.05)


@lru_cache(maxsize=4)
def load_hobby_catalog(path: Path | None = None) -> tuple[HobbyTemplate, ...]:
    """Load + cache the hobbies catalog. Returns a tuple so lru_cache
    stays hashable. Duplicate ids and unknown trait axes raise
    ValueError — same defensive contract as load_aspirations_catalog.
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "hobbies" not in raw:
        raise ValueError(f"hobbies catalog at {p} missing 'hobbies' top-level key")
    out: list[HobbyTemplate] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["hobbies"]):
        tpl = HobbyTemplate.model_validate(entry)
        if tpl.id in seen:
            raise ValueError(f"duplicate hobby id '{tpl.id}' at index {idx}")
        if tpl.trait_affinity not in _TRAIT_AXES:
            raise ValueError(
                f"hobby '{tpl.id}' uses unknown trait_affinity '{tpl.trait_affinity}'"
            )
        seen.add(tpl.id)
        out.append(tpl)
    if not out:
        raise ValueError(f"hobbies catalog at {p} has no hobby entries")
    return tuple(out)


def _neuroticism_factor(neuroticism: float) -> float:
    """Project the -2..+2 neuroticism axis to [0, 1]. A stoic
    (neuroticism=-2) gets factor 0; an average person sits at 0.5;
    a deeply anxious one (neuroticism=+2) hits 1.0. The factor scales
    the per-tick engagement decay so anxious people lose interest in
    hobbies faster.
    """
    u = (neuroticism + 2.0) / 4.0
    return max(0.0, min(1.0, u))


def _affinity_weight(traits_value: float) -> float:
    """Pickup-weight for a hobby template given the protagonist's value
    on the template's trait_affinity axis. The axis runs -2..+2; we
    shift into [0.1, 4.1] so even a -2 protagonist has nonzero chance
    of picking ANY hobby but is overwhelmingly biased toward axes they
    actually score high on.
    """
    return max(0.1, traits_value + 2.1)


class HobbiesAgent(AgentBase):
    """Owns Character.hobbies: pickup, decay, and stress-relief flow.

    Tick order:
      1. For each existing hobby, increment years_practiced and decay
         engagement_level by _BASE_ENGAGEMENT_DECAY * neuroticism_factor.
      2. If age >= _PICKUP_AGE, openness > 0, and the protagonist holds
         fewer than _MAX_HOBBIES hobbies, roll a 3% pickup. On hit, draw
         a NEW hobby (not already owned) from the catalog weighted by
         trait_affinity match.
      3. Apply per-hobby stress relief = stress_relief * engagement_level
         summed across all active hobbies.

    The agent emits no events in Phase B — hobby pickup is too granular
    for the narrative weaver and stress relief shows up as a smoother
    stress_load curve, not a discrete event.
    """

    name = "hobbies"

    def __init__(self, name: str | None = None, *, catalog_path: Path | None = None) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("hobbies")
        prot = world.protagonist()
        age = year - prot.birth_year

        # Step 1: age + decay existing hobbies. Neuroticism scales decay.
        n_factor = _neuroticism_factor(prot.traits.neuroticism)
        decay = _BASE_ENGAGEMENT_DECAY * n_factor
        for hobby in prot.hobbies:
            hobby.years_practiced = min(100, hobby.years_practiced + 1)
            hobby.engagement_level = max(0.0, min(1.0, hobby.engagement_level - decay))

        # Step 2: maybe pick up a new hobby. Gate has four doors:
        # adult enough, open enough, slot free, and the dice roll.
        gate_open = (
            age >= _PICKUP_AGE
            and prot.traits.openness > _OPENNESS_GATE
            and len(prot.hobbies) < _MAX_HOBBIES
            and rng.random() < _PICKUP_PROB_PER_YEAR
        )
        if gate_open:
            picked = self._pick_new_hobby(prot.hobbies, prot.traits, rng)
            if picked is not None:
                prot.hobbies.append(Hobby(
                    id=picked.id,
                    name=picked.name,
                    engagement_level=_FRESH_ENGAGEMENT,
                    years_practiced=0,
                ))

        # Step 3: stress relief from currently active hobbies.
        if prot.hobbies:
            templates = self._templates_by_id()
            relief = 0.0
            for hobby in prot.hobbies:
                tpl = templates.get(hobby.id)
                if tpl is None:
                    continue
                relief += tpl.stress_relief * hobby.engagement_level
            prot.health.stress_load = max(0.0, prot.health.stress_load - relief)

        return []

    def _pick_new_hobby(
        self,
        existing: list[Hobby],
        traits: TraitVector,
        rng: random.Random,
    ) -> HobbyTemplate | None:
        """Weighted pick from the catalog, skipping hobbies the
        protagonist already owns. Weight per template = shifted value of
        the matched trait axis so high-axis protagonists strongly prefer
        their best-fit hobbies while still allowing the occasional
        out-of-character pickup. Returns None if every catalog entry is
        already held (only possible when _MAX_HOBBIES > catalog size).
        """
        owned = {h.id for h in existing}
        catalog = load_hobby_catalog(self._catalog_path)
        candidates = [tpl for tpl in catalog if tpl.id not in owned]
        if not candidates:
            return None
        weights = [
            _affinity_weight(getattr(traits, tpl.trait_affinity))
            for tpl in candidates
        ]
        return rng.choices(candidates, weights=weights, k=1)[0]

    def _templates_by_id(self) -> dict[str, HobbyTemplate]:
        """Lazy id->template index. Rebuilt cheaply since lru_cache
        keeps the catalog tuple resident."""
        return {tpl.id: tpl for tpl in load_hobby_catalog(self._catalog_path)}


__all__ = ["HobbiesAgent", "HobbyTemplate", "load_hobby_catalog"]
