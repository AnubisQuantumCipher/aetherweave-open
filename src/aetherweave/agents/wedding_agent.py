"""WeddingAgent — emits a "Wedding day" social event when a marriage lands.

The FamilyAgent (and any future marriage emitter) records the marriage on
``Character.values_alignment["marriage_year"]`` and emits a ``family``-
category Event tagged ``marriage``. This agent picks that signal up and
emits a paired ceremony event so the calendar carries an explicit
"the wedding itself happened" record — useful for downstream curators,
memoir agents, and UI surfaces that show a ceremony beat separate from
the legal/relationship transition.

Idempotency: only ever emit one "Wedding day" per year. We scan the
event_log for both the trigger and any prior emission, so a re-tick (or
multiple marriage-tagged events landing in the same year) cannot double-
fire. Decision-category events are excluded from the trigger scan
because they encode player choices, not realized world events.

Determinism: ``rng_factory("wedding")`` reserves a dedicated stream
even though the current rules path is fully deterministic — leaves room
for future ceremony-flavor jitter without breaking the contract.

Order: this agent reads ``world.event_log`` filtered by current year, so
it MUST run AFTER any agent that emits marriage-tagged events (chiefly
FamilyAgent).
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

_TRIGGER_TAG: str = "marriage"
_CEREMONY_TITLE: str = "Wedding day"


class WeddingAgent(AgentBase):
    """Mirrors marriage-tagged events with a paired ceremony beat."""

    name = "wedding"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng_factory("wedding")  # reserve the deterministic stream for future jitter

        trigger: Event | None = None
        ceremony_already_emitted = False
        for ev in world.event_log:
            if ev.year != year:
                continue
            if ev.title == _CEREMONY_TITLE:
                ceremony_already_emitted = True
                continue
            if ev.category == "decision":
                continue
            if _TRIGGER_TAG in ev.tags and "third_party" not in ev.tags and trigger is None:
                trigger = ev

        if trigger is None or ceremony_already_emitted:
            return []

        return [Event(
            year=year,
            category="social",
            title=_CEREMONY_TITLE,
            description=f"Ceremony for the marriage recorded this year: {trigger.description}",
            involved=list(trigger.involved),
            tags=["wedding", "marriage", "ceremony"],
            ripple_horizon=2,
            impacts={"mental_stability": 6.0, "stress_load": -0.05}, origin="agent:wedding",
        )]


__all__ = ["WeddingAgent"]
