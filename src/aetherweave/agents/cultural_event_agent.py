"""CulturalEventAgent — periodic joyful cultural moments (concerts, sport, theater).

Each tick the agent rolls a per-year probability for a small cultural
outing — a concert, a stadium derby, a play, a parade. The base rate is
15% per year, gated multiplicatively on the protagonist's openness and
extraversion: an extraverted curious person hits the cap, a withdrawn
guarded one effectively never fires. On a hit the agent picks one entry
from ``data/cultural_events.yaml`` weighted by valence and filtered to
entries whose ``[age_min, age_max]`` brackets the protagonist's current
age, then emits a single ``category="social"`` Event with the catalog's
title + tags and a small positive impact bundle (a mental-stability
bump and a stress relief). Ripple horizon is intentionally 1 — joy fades
fast and shouldn't shadow long-running grief or career arcs.

Determinism contract: every random draw routes through
``rng_factory("cultural")`` so a replay at the same (seed, year) picks
the same gate-roll AND the same weighted catalog entry. Catalog load is
cached + content-addressable on the YAML path.
"""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

_DEFAULT_CATALOG_PATH = (
    catalog_path("cultural_events.yaml")
)

# Base per-tick probability before the trait gate. Tuned so a perfectly
# extraverted+open protagonist hits the full 15%, and a neutral one
# (traits at 0) lands near 7.5% — roughly one cultural moment every 13y.
_BASE_PROBABILITY: float = 0.15

# Per-Event ripple horizon. Joyful cultural moments are real but
# ephemeral; they shouldn't echo for years the way grief or fame do.
_RIPPLE_HORIZON: int = 1

# Event impacts copied verbatim onto every emitted Event so downstream
# consumers (consequence, memoir) see the same positive nudge regardless
# of which catalog entry fired.
_IMPACTS: dict[str, float] = {"mental_stability": 1.5, "stress_load": -0.04}


class CulturalEventSpec(BaseModel):
    """One YAML entry. Pydantic-strict so a typo fails at load time."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    title: str
    valence: float = Field(ge=0.2, le=0.6)
    tags: list[str] = Field(min_length=1)
    age_min: int = Field(ge=0, le=120)
    age_max: int = Field(ge=0, le=120)


@lru_cache(maxsize=4)
def load_cultural_events(path: Path | None = None) -> tuple[CulturalEventSpec, ...]:
    """Load + validate the cultural events catalog, cached per path.

    Mirrors the pets / religion / aspirations loaders: top-level must be
    a dict with an ``events`` list; entries are strict-validated; any
    duplicate id or missing ``events`` key fails closed with ValueError.
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "events" not in raw:
        raise ValueError(f"cultural events catalog at {p} missing 'events' top-level key")
    out: list[CulturalEventSpec] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["events"]):
        spec = CulturalEventSpec.model_validate(entry)
        if spec.id in seen:
            raise ValueError(f"duplicate cultural event id '{spec.id}' at index {idx}")
        if spec.age_max < spec.age_min:
            raise ValueError(
                f"cultural event '{spec.id}' has age_max ({spec.age_max}) < age_min ({spec.age_min})"
            )
        seen.add(spec.id)
        out.append(spec)
    if not out:
        raise ValueError(f"cultural events catalog at {p} has no events")
    return tuple(out)


def _gate_value(openness: float, extraversion: float) -> float:
    """Compute the multiplicative trait gate, clamped to [0, 1].

    Formula from the spec: ``(openness + extraversion) / 4 + 0.5``. With
    both traits in [-2, +2], the raw value runs [-0.5, +1.5]; we clamp
    so neutral traits land at exactly 0.5 (half the base rate) and the
    extremes saturate at 0 / 1 of the base rate.
    """
    raw = (openness + extraversion) / 4.0 + 0.5
    if raw < 0.0:
        return 0.0
    if raw > 1.0:
        return 1.0
    return raw


class CulturalEventAgent(AgentBase):
    """Owns the per-tick joyful cultural moment.

    The agent is stateless across ticks — no streaks, no latches — so a
    save/load round-trip is invisible. The catalog path can be overridden
    for tests; the default resolves to ``data/cultural_events.yaml``.
    """

    name = "cultural"

    def __init__(self, name: str | None = None, *, catalog_path: Path | None = None) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("cultural")
        prot = world.protagonist()

        gate = _gate_value(prot.traits.openness, prot.traits.extraversion)
        probability = _BASE_PROBABILITY * gate
        if rng.random() >= probability:
            return []

        age = year - prot.birth_year
        catalog = load_cultural_events(self._catalog_path)
        eligible = [spec for spec in catalog if spec.age_min <= age <= spec.age_max]
        if not eligible:
            return []

        picked = self._weighted_pick(eligible, rng)
        return [Event(
            year=year,
            category="social",
            title=picked.title,
            description=(
                f"At {age}, {prot.name} spent the evening at {picked.title.lower()} — "
                "small joys that compound."
            ),
            impacts=dict(_IMPACTS),
            tags=list(picked.tags),
            ripple_horizon=_RIPPLE_HORIZON, origin="agent:cultural_event",
        )]

    @staticmethod
    def _weighted_pick(
        eligible: list[CulturalEventSpec], rng: random.Random
    ) -> CulturalEventSpec:
        """Valence-weighted pick. Higher valence = cheerier = more common."""
        weights = [spec.valence for spec in eligible]
        return rng.choices(eligible, weights=weights, k=1)[0]


__all__ = ["CulturalEventAgent", "CulturalEventSpec", "load_cultural_events"]
