"""HealthScreeningAgent — periodic preventive screening from age 40+.

Mid-life onward, an annual checkup catches things early. The agent only
fires after age 40 because that's when guidelines (and real risk curves)
start to bite. Conscientious people show up more reliably; their tick
probability scales with that trait. When the protagonist is already
running low on vitality (< 50), a screening hit is more likely to surface
a previously-silent chronic — modeled as an early diagnosis event whose
``impacts`` push trajectories toward better outcomes than a late catch
would. When vitality is fine, the screening simply comes back clear and
nudges stress down a hair.

Determinism: every random draw routes through ``rng_factory("screening")``
so a replay at the same seed produces the same screening cadence and
diagnosis selection.
"""
from __future__ import annotations

import random

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

_SCREENING_AGE_FLOOR: int = 40

# Base + per-conscientiousness-unit boost. Cons ranges -2..+2; a maxed-out
# +2.0 lifts the screening rate by 16 pts on top of the 20% base, a -2.0
# pulls it down by 16 pts. The clamp keeps the probability sensible.
_BASE_SCREENING_PROB: float = 0.20
_CONS_BOOST_PER_UNIT: float = 0.08
_MIN_SCREENING_PROB: float = 0.02
_MAX_SCREENING_PROB: float = 0.80

# Low-vitality flag + early-diagnosis branch.
_LOW_VITALITY_THRESHOLD: float = 50.0
_EARLY_DIAGNOSIS_PROB: float = 0.30

# Conditions a screening can catch early. Kept domain-aligned with the
# BiologyAgent draws so the mitigation reads consistent with the rest of
# the health model.
_EARLY_CATCH_POOL: tuple[str, ...] = (
    "hypertension",
    "type 2 diabetes",
    "early-stage cancer",
    "coronary disease",
)


class HealthScreeningAgent(AgentBase):
    """Annual checkup slice. Only active at age >= 40."""

    name = "health_screening"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("screening")
        prot = world.protagonist()
        age = year - prot.birth_year
        if age < _SCREENING_AGE_FLOOR:
            return []

        prob = _screening_probability(prot.traits.conscientiousness)
        if rng.random() >= prob:
            return []

        if prot.health.vitality < _LOW_VITALITY_THRESHOLD and rng.random() < _EARLY_DIAGNOSIS_PROB:
            return [_early_diagnosis_event(year, age, rng)]
        return [_clear_screening_event(year, age)]


def _screening_probability(conscientiousness: float) -> float:
    """Map conscientiousness to a clamped screening probability."""
    raw = _BASE_SCREENING_PROB + _CONS_BOOST_PER_UNIT * conscientiousness
    return max(_MIN_SCREENING_PROB, min(_MAX_SCREENING_PROB, raw))


def _clear_screening_event(year: int, age: int) -> Event:
    return Event(
        year=year,
        category="health",
        title="Annual screening — clear",
        description=(
            f"At {age}, the annual checkup comes back clean. "
            f"No new flags; a quiet kind of relief."
        ),
        impacts={"stress_load": -0.02},
        tags=["screening", "preventive"],
        ripple_horizon=1, origin="agent:health_screening",
    )


def _early_diagnosis_event(year: int, age: int, rng: random.Random) -> Event:
    condition = rng.choice(_EARLY_CATCH_POOL)
    return Event(
        year=year,
        category="health",
        title=f"Early diagnosis: {condition}",
        description=(
            f"At {age}, routine screening catches {condition} early — "
            f"before symptoms, before the trajectory hardens. "
            f"Treatment starts on the front foot."
        ),
        # Mitigating signal: small stress bump from the news, but the
        # early catch is itself a survival advantage downstream. Other
        # systems (mortality, ribbons) can key off the 'early_catch' tag.
        impacts={"stress_load": 0.03, "vitality": 2.0},
        tags=["screening", "preventive", "early_catch", "diagnosis", condition],
        ripple_horizon=2, origin="agent:health_screening",
    )


__all__ = ["HealthScreeningAgent"]
