"""TravelAgent — optional relocation slice of the per-year tick.

Once per ~10 years a low-probability roll asks: should the protagonist
pull up roots and chase a better opportunity score? Openness, risk
tolerance, and being single all nudge the dice toward yes; marriage
halves the urge.

When a relocation fires the agent:
  1. Picks a candidate Location with opportunity_score STRICTLY greater
     than the protagonist's current location (monotone upgrade ladder).
  2. Rewrites ``Character.location_id`` to the new id.
  3. Emits ``Event(category='decision', tags=['move'], origin="agent:travel")`` with
     ``ripple_horizon=0`` — the move is fully resolved within the
     transition year, not a ripple seed.
  4. Bumps ``stress_load +0.15`` that year (uprooting tax).
  5. Stamps the relocation year on ``values_alignment['last_move_year']``
     so we can apply the +0.02 opportunity-driven income bump in
     subsequent years AND so a 10-year cooldown gate keeps the agent
     from emitting a relocation every tick.

Determinism: every random draw routes through ``rng_factory("travel")``.
The location catalog is loaded once + lru_cached at module scope.

Order: TravelAgent has no hard dependency on other agents; the move is
a personal decision flavor. Registering it after StressAgent means the
+0.15 stress bump shows up in the stress trajectory the same tick.
"""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

import yaml

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.models.location import Location

# Catalog path resolved relative to repo root, same pattern events.py uses.
_DEFAULT_CATALOG_PATH = (
    catalog_path("locations_catalog.yaml")
)

# Base per-year relocation probability. The trait + marriage multipliers
# below scale it; the cooldown gate guarantees a hard "once per ~10
# years" ceiling regardless of how high the multipliers push.
_BASE_RELOCATION_PROB = 0.01
# Trait coefficients — each +1.0 of openness / risk_tolerance adds this
# much to the probability. Sized so an extreme outlier (both at +2.0)
# roughly triples the base rate, still well under 0.10/yr.
_OPENNESS_COEF = 0.01
_RISK_TOLERANCE_COEF = 0.01
# Marriage halves the urge — spec calls for "halved if married".
_MARRIAGE_MULTIPLIER = 0.5
# Hard cooldown — no relocation within this many years of the last one.
_COOLDOWN_YEARS = 10
# Stress bump applied in the transition year only.
_TRANSITION_STRESS_BUMP = 0.15
# Per-year income bump applied in years AFTER the transition. Scaled by
# (new_opportunity - old_opportunity) so a marginal upgrade pays less
# than a Hometown → Capitol leap.
_POST_MOVE_INCOME_BUMP_BASE = 0.02
# Keys we stash on values_alignment to track relocation history without
# widening the Character schema.
_VALUES_LAST_MOVE_YEAR = "last_move_year"
_VALUES_LAST_MOVE_OPPORTUNITY_DELTA = "last_move_opportunity_delta"


@lru_cache(maxsize=4)
def load_locations_catalog(path: Path | None = None) -> tuple[Location, ...]:
    """Load + cache the YAML locations catalog. Tuple keeps cache hashable.

    Raises FileNotFoundError if the catalog is missing; ValueError if any
    entry is malformed (so a typo never silently disappears).
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "locations" not in raw:
        raise ValueError(
            f"locations catalog at {p} missing 'locations' top-level key"
        )
    entries: list[Location] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw["locations"]):
        loc = Location.model_validate(entry)
        if loc.id in seen_ids:
            raise ValueError(f"duplicate location id '{loc.id}' at index {idx}")
        seen_ids.add(loc.id)
        entries.append(loc)
    return tuple(entries)


class TravelAgent(AgentBase):
    """Owns optional relocation and the small post-move opportunity bump.

    Holds the catalog path so tests can swap in a fixture catalog without
    touching the shared lru_cache.
    """

    name = "travel"

    def __init__(
        self,
        name: str | None = None,
        catalog_path: Path | None = None,
    ) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path

    def _catalog(self) -> tuple[Location, ...]:
        return load_locations_catalog(self._catalog_path)

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("travel")
        prot = world.protagonist()

        # Lazily populate the world's locations registry on first tick.
        # We do this every tick under an empty-check so a re-loaded save
        # without locations still gets seeded.
        if not world.locations:
            world.locations = {loc.id: loc for loc in self._catalog()}

        # Apply the post-move opportunity-driven income bump first so the
        # transition year itself doesn't accidentally pay an income bump
        # on top of the stress hit. The bump runs for every year AFTER
        # the move where the protagonist is employed.
        self._apply_post_move_income_bump(world, year)

        # Cooldown gate: no relocation within _COOLDOWN_YEARS of the last
        # one. New protagonists with no recorded move bypass this gate.
        last_move = prot.values_alignment.get(_VALUES_LAST_MOVE_YEAR)
        if last_move is not None and (year - int(last_move)) < _COOLDOWN_YEARS:
            return []

        # Compute the relocation probability. Marriage halves it; openness
        # and risk_tolerance push it up. Clamped to [0, 1] for safety.
        prob = _BASE_RELOCATION_PROB
        prob += _OPENNESS_COEF * max(0.0, prot.traits.openness)
        prob += _RISK_TOLERANCE_COEF * max(0.0, prot.traits.risk_tolerance)
        from aetherweave.simulation.personal_contracts import Ledger
        if world.relationship_journey and Ledger(world,prot.id).housemate:
            return []  # Do not silently separate a confirmed household.
        if _is_married(prot,world):
            prob *= _MARRIAGE_MULTIPLIER
        prob = max(0.0, min(1.0, prob))

        if rng.random() >= prob:
            return []

        # Pick a candidate location strictly better than current.
        current_loc = world.locations.get(prot.location_id)
        current_score = (
            current_loc.opportunity_score if current_loc is not None else 0.0
        )
        candidates = [
            loc for loc in world.locations.values()
            if loc.id != prot.location_id
            and loc.opportunity_score > current_score
        ]
        if not candidates:
            return []

        # Weighted pick — higher opportunity_score is proportionally more
        # attractive. Stable ordering by id before the weighted draw so
        # the same seed always reaches the same candidate.
        candidates.sort(key=lambda loc: loc.id)
        weights = [loc.opportunity_score for loc in candidates]
        chosen = rng.choices(candidates, weights=weights, k=1)[0]

        opportunity_delta = chosen.opportunity_score - current_score
        prot.location_id = chosen.id
        # Append-only history feeds distinct-locations ribbon gating
        # (the_globetrotter, world_traveler). Idempotent on the current
        # id so a same-id relocation never appears twice in a row.
        if not prot.location_id_history or prot.location_id_history[-1] != chosen.id:
            prot.location_id_history = [*prot.location_id_history, chosen.id]
        prot.values_alignment[_VALUES_LAST_MOVE_YEAR] = float(year)
        prot.values_alignment[_VALUES_LAST_MOVE_OPPORTUNITY_DELTA] = float(
            opportunity_delta
        )

        # Transition-year stress hit. Clamped through the health setter.
        prot.health.stress_load = max(
            0.0, min(1.0, prot.health.stress_load + _TRANSITION_STRESS_BUMP)
        )

        return [
            Event(
                year=year,
                category="decision",
                title=f"Relocated to {chosen.name}",
                description=(
                    f"{prot.name} packs up and moves to {chosen.name}, "
                    f"chasing a better opportunity score."
                ),
                impacts={"stress_load": _TRANSITION_STRESS_BUMP},
                tags=["move", "relocation"],
                ripple_horizon=0, origin="agent:travel",
            )
        ]

    @staticmethod
    def _apply_post_move_income_bump(world: WorldState, year: int) -> None:
        """Apply the +0.02 * opportunity_delta income bump in years AFTER
        the transition year. Skipped on the move year itself and skipped
        if the protagonist holds no current occupation.
        """
        prot = world.protagonist()
        last_move = prot.values_alignment.get(_VALUES_LAST_MOVE_YEAR)
        if last_move is None:
            return
        if year <= int(last_move):
            return
        delta = float(
            prot.values_alignment.get(_VALUES_LAST_MOVE_OPPORTUNITY_DELTA, 0.0)
        )
        if delta <= 0.0:
            return
        occ = prot.career.current_occupation
        if occ is None:
            return
        # +0.02 base * delta — a Hometown → Capitol leap (delta ~0.55)
        # pays ~1.1% / yr, a marginal upgrade (delta ~0.05) pays ~0.1%.
        scale = 1.0 + _POST_MOVE_INCOME_BUMP_BASE * delta
        prot.career.reprice_wage(round(occ.income * scale, 2))
        prot.career.current_occupation = occ


def _is_married(character, world=None) -> bool:
    from aetherweave.simulation.personal_contracts import is_married
    return is_married(character,world)


__all__ = ["TravelAgent", "load_locations_catalog"]
