"""Data-driven event catalog + curator.

EventTemplate mirrors entries in ``data/event_catalog.yaml``. The catalog is
loaded once and cached. The EventCurator picks at most one event per year,
filtered by age range and trait gates, weighted by base_weight and a mild
valence-affinity bias (slightly favors events that match the protagonist's
current emotional tilt without overwhelming the catalog distribution).

The curator is pure: deterministic given the same RNG. The engine owns RNG
construction (``make_rng(seed, year, "events")``) so reruns reproduce.
"""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.models import Event, WorldState
from aetherweave.models.traits import TraitVector

EventCategory = Literal["health", "career", "social", "family", "world", "chaos", "decision"]

# Roughly 30% of years should fire an event in Phase 1. The engine still owns
# the actual roll so missions/tests can override by patching pick().
EVENT_FIRE_PROBABILITY = 0.30

# Default catalog location relative to repo root.
_DEFAULT_CATALOG_PATH = catalog_path("event_catalog.yaml")

# wealth_proxy is a 0-10 scalar derived from liquid savings: every $1M
# of liquid savings adds 1 unit, capped at 10 (so $10M+ all map to the
# maximum band). Catalog events expose `wealth_gate_min` as a floor —
# the curator filters out templates whose floor exceeds the
# protagonist's current proxy. The proxy intentionally ignores real
# estate / depreciating assets to keep the gate liquid-only (a paper-
# rich, cash-poor protagonist should not unlock "Featured in Forbes").
_WEALTH_PROXY_UNIT: float = 1_000_000.0
_WEALTH_PROXY_CEILING: float = 10.0


def wealth_proxy(liquid_savings: float) -> float:
    """Return the 0..10 wealth_proxy band for a given liquid_savings.

    Pure function so callers can test the gate without a full world.
    Negative savings (debt-dominant) clamp to zero.
    """
    if liquid_savings <= 0.0:
        return 0.0
    proxy = liquid_savings / _WEALTH_PROXY_UNIT
    return min(_WEALTH_PROXY_CEILING, proxy)


class EventTemplate(BaseModel):
    """One YAML entry. Validated on load."""

    model_config = ConfigDict(strict=False, extra="forbid")

    id: str
    category: EventCategory
    title: str
    description: str
    age_min: int = Field(ge=0, le=120)
    age_max: int = Field(ge=0, le=120)
    trait_gates: dict[str, float] = Field(default_factory=dict)
    wealth_gate_min: float | None = None
    valence: float = Field(ge=-1.0, le=1.0)
    tags: list[str] = Field(default_factory=list)
    base_weight: float = 1.0
    impacts: dict[str, float] = Field(default_factory=dict)
    ripple_horizon: int = 3
    # Quality-Based Narrative (Fallen London). quality_gates: each named
    # quality must be at or above its level for this storylet to be
    # eligible. grants_qualities: applied (added) to the protagonist's
    # qualities when this event fires. arc: optional label grouping a
    # storylet chain (Grandfather-Clock / Staircase). All default to empty
    # so the 65 existing catalog entries stay valid under extra="forbid".
    quality_gates: dict[str, int] = Field(default_factory=dict)
    grants_qualities: dict[str, int] = Field(default_factory=dict)
    arc: str = ""

    def in_age_range(self, age: int) -> bool:
        return self.age_min <= age <= self.age_max

    def quality_gates_pass(self, qualities: dict[str, int]) -> bool:
        """Every gated quality must be at or above its required level.
        Fail-closed by construction: a missing quality reads as level 0."""
        for name, required in self.quality_gates.items():
            if qualities.get(name, 0) < int(required):
                return False
        return True

    def trait_gates_pass(self, traits: TraitVector) -> bool:
        """Each gate key is ``<field>_min`` or ``<field>_max``.

        Unknown fields cause the gate to fail closed (defensive).
        """
        for gate_name, threshold in self.trait_gates.items():
            field, _, kind = gate_name.rpartition("_")
            if field not in type(traits).model_fields:
                return False
            current = getattr(traits, field)
            if kind == "min" and current < threshold:
                return False
            if kind == "max" and current > threshold:
                return False
        return True


@lru_cache(maxsize=4)
def load_event_catalog(path: Path | None = None) -> tuple[EventTemplate, ...]:
    """Load + cache the YAML catalog. Returns a tuple so the cache stays hashable.

    Raises FileNotFoundError if the catalog is missing; ValueError if any entry
    is malformed (so a typo never silently disappears from the rotation).
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "events" not in raw:
        raise ValueError(f"event catalog at {p} missing 'events' top-level key")
    entries: list[EventTemplate] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw["events"]):
        tpl = EventTemplate.model_validate(entry)
        if tpl.id in seen_ids:
            raise ValueError(f"duplicate event id '{tpl.id}' at index {idx}")
        if tpl.age_max < tpl.age_min:
            raise ValueError(f"event '{tpl.id}' has age_max < age_min")
        seen_ids.add(tpl.id)
        entries.append(tpl)
    return tuple(entries)


class EventCurator:
    """Picks at most one event per year based on context.

    Construction is cheap; the catalog is loaded lazily through the lru_cache.
    Pass an explicit ``catalog_path`` to use a custom catalog (useful for tests).
    """

    def __init__(self, catalog_path: Path | None = None) -> None:
        self._catalog_path = catalog_path

    def catalog(self) -> tuple[EventTemplate, ...]:
        return load_event_catalog(self._catalog_path)

    def _eligible(self, world: WorldState, age: int) -> list[EventTemplate]:
        prot = world.protagonist()
        proxy = wealth_proxy(prot.finances.liquid_savings)
        out: list[EventTemplate] = []
        context = getattr(world, "_life_context", None)
        from aetherweave.simulation.relationship_annual import allows_catalog_template
        for tpl in self.catalog():
            if not allows_catalog_template(world, tpl.id):
                continue
            if context is not None and tpl.category not in context.allowed_event_categories:
                continue
            if not tpl.in_age_range(age):
                continue
            if not tpl.trait_gates_pass(prot.traits):
                continue
            if tpl.wealth_gate_min is not None and proxy < tpl.wealth_gate_min:
                continue
            if not tpl.quality_gates_pass(prot.qualities):
                continue
            out.append(tpl)
        return out

    @staticmethod
    def _weight(tpl: EventTemplate, mood: float) -> float:
        # Mild affinity: events whose valence sign matches world_econ_mood get a
        # small boost. Keep the factor close to 1 so base_weight stays dominant
        # and the catalog distribution remains legible.
        affinity = 1.0 + 0.25 * max(-1.0, min(1.0, tpl.valence * mood))
        return max(0.0001, tpl.base_weight * affinity)

    def pick(self, world: WorldState, age: int, rng: random.Random) -> Event | None:
        """Return one Event or None for the year.

        ``rng`` must be the year/category-scoped RNG (engine passes the events
        stream). The first roll gates on EVENT_FIRE_PROBABILITY; the second is
        a weighted choice over the filtered catalog.
        """
        if rng.random() >= EVENT_FIRE_PROBABILITY:
            return None
        eligible = self._eligible(world, age)
        if not eligible:
            return None
        weights = [self._weight(tpl, world.world_econ_mood) for tpl in eligible]
        tpl = rng.choices(eligible, weights=weights, k=1)[0]
        return self._fire(world, age, tpl)

    def _fire(self, world: WorldState, age: int, tpl: EventTemplate) -> Event:
        """Shared commit path for plain and storyteller-weighted selection."""
        event = self._render(world, age, tpl)
        self._apply_grants(world, tpl)
        return event

    @staticmethod
    def _apply_grants(world: WorldState, tpl: EventTemplate) -> None:
        """Apply a fired storylet's quality grants to the protagonist. This
        is how a QBN arc advances: a storylet grants the quality the next
        rung gates on. Additive + idempotent per fire; deterministic."""
        if not tpl.grants_qualities:
            return
        prot = world.protagonist()
        q = dict(prot.qualities)
        for name, delta in tpl.grants_qualities.items():
            q[name] = q.get(name, 0) + int(delta)
        prot.qualities = q

    @staticmethod
    def _render(world: WorldState, age: int, tpl: EventTemplate) -> Event:
        prot = world.protagonist()
        try:
            description = tpl.description.format(name=prot.name, age=age)
        except (KeyError, IndexError):
            # An unknown placeholder shouldn't crash the year; fall back to raw.
            description = tpl.description
        impacts: dict[str, float] = {k: float(v) for k, v in tpl.impacts.items()}
        return Event(
            year=world.current_year,
            category=tpl.category,
            title=tpl.title,
            description=description,
            impacts=impacts,
            tags=list(tpl.tags),
            ripple_horizon=tpl.ripple_horizon, origin="rule:curator",
        )


# Engine-side impact application kept here so the catalog schema and the writer
# stay co-located; engine.py just calls apply_event_impacts.

_HEALTH_KEYS = {"vitality", "mental_stability", "stress_load", "trauma_load"}
_CAREER_KEYS = {"human_capital", "performance_score"}


def apply_event_impacts(world: WorldState, event: Event) -> dict[str, float]:
    """Apply impacts dict to protagonist health/career, returning the deltas
    actually written (post-clamp). Unknown keys are recorded but ignored.

    Clamping piggybacks on the pydantic field constraints via validate_assignment
    on HealthState — values outside [0, 100] / [0, 1] get clipped here so the
    setter never raises mid-year.
    """
    prot = world.protagonist()
    health = prot.health.model_copy(deep=True)
    career = prot.career.model_copy(deep=True)
    applied: dict[str, float] = {}

    for key, delta in event.impacts.items():
        if key in _HEALTH_KEYS:
            current = getattr(health, key)
            new = current + float(delta)
            if key in {"vitality", "mental_stability"}:
                new = max(0.0, min(100.0, new))
            else:
                new = max(0.0, min(1.0, new))
            setattr(health, key, new)
            applied[key] = new - current
        elif key in _CAREER_KEYS:
            current = getattr(career, key)
            new = current + float(delta)
            if key == "performance_score":
                new = max(0.0, min(1.0, new))
            else:
                # human_capital is bounded [0, 120] on CareerState.
                new = max(0.0, min(120.0, new))
            setattr(career, key, new)
            applied[key] = new - current
        else:
            # Unknown impact key — keep it in the returned dict so caller can log.
            applied[key] = 0.0

    prot.health = health
    prot.career = career
    return applied


__all__: list[str] = [
    "EVENT_FIRE_PROBABILITY",
    "EventCategory",
    "EventCurator",
    "EventTemplate",
    "apply_event_impacts",
    "load_event_catalog",
    "wealth_proxy",
]
