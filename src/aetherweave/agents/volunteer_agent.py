"""VolunteerAgent — high-agreeableness protagonists occasionally volunteer.

Agreeableness is the trait most strongly correlated with prosocial
behavior. Each tick we roll a small probability proportional to it; on a
hit we emit a single ``social`` event tagged with ``volunteer`` and
``altruism``. The event carries impacts that downstream systems
(consequence ripple, narrator) consume: a modest mental-stability boost
and a small stress-load relief — volunteering literally feels good for
people wired this way.

The probability is bounded above by 0.30 so even a perfectly agreeable
saint volunteers at most ~3 years in 10; below zero it's clamped to zero
so a misanthrope never volunteers off the trait floor.

Determinism: the gate roll routes through ``rng_factory("volunteer")``.
The category string is unique to this agent so seed/year collisions with
sibling agents are impossible.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# Trait coefficient: agreeableness sits on a -2..+2 axis; at full +2 the
# raw product hits 0.20, well below the cap. The cap activates only when
# downstream callers patch the axis to a wider range.
_AGREE_COEF: float = 0.10
_PROB_CAP: float = 0.30


class VolunteerAgent(AgentBase):
    """Owns the volunteer probability gate; emits a social event on hit.

    Stateless across ticks — the gate is a pure function of the current
    agreeableness and the seeded RNG stream, so replays at the same seed
    produce identical volunteer years.
    """

    name = "volunteer"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("volunteer")
        prot = world.protagonist()

        prob = min(_PROB_CAP, max(0.0, prot.traits.agreeableness * _AGREE_COEF))
        if rng.random() >= prob:
            return []

        return [Event(
            year=year,
            category="social",
            title="Volunteered with the community",
            description=(
                f"At year {year}, {prot.name} spent time volunteering — "
                "small hours, real lift."
            ),
            actor_id=prot.id,
            tags=["volunteer", "altruism"],
            ripple_horizon=2,
            impacts={"mental_stability": 1.5, "stress_load": -0.03}, origin="agent:volunteer",
        )]


__all__ = ["VolunteerAgent"]
