"""FuneralAgent — emits a single "Funeral attended" event when the
protagonist has a non-pet loss this year that hasn't yet been ritualized.

This is the human-loss mirror of the pet "Lost {name}" ritual handled by
PetsAgent: GriefAgent already accumulates the emotional weight of a
bonded NPC's death, but it does not represent the social ritual of
showing up to a funeral. FuneralAgent fills that gap.

Corrected schema-2 scan: require a current-year, specifically involved
GriefAgent loss with a known human's recorded death in the prior year.
The funeral links the exact grief event index, protagonist and deceased.
The historical schema-1 scan is retained solely for frozen replay: it accepts
a same-year non-pet loss tag. In either version no second funeral is emitted
for the same year; the funeral event is tagged ``funeral`` + ``ritual`` with a
one-year ripple horizon and a small negative ``mental_stability``
impact (the day-of dip — not the long grief tail, which GriefAgent
owns separately).

Idempotency: the per-year emit gate is reading the event_log itself,
which means re-running the same tick on the same world does NOT emit a
second Funeral. This matches the pattern PetsAgent / GriefAgent use to
stay safe under save/load and tick-replay.

Determinism: ``rng_factory("funeral")`` is reserved at the top of every
tick. The current rule path is fully deterministic on the event log,
but the rng handle is held so future flavor variance (description
copy, ritual flavor tags) stays inside the determinism contract.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# Impacts the day-of ritual itself applies. Magnitude is small because
# GriefAgent already carries the multi-year grief weight; this is the
# acute, single-day ritual cost — sitting through the service, the
# graveside, the wake.
_FUNERAL_MENTAL_DELTA: float = -2.0

# Ripple horizon: one year. Short on purpose — the *ritual* is a
# bounded act. The deeper, longer ripple already lives on the source
# loss event (grief / family / health) the funeral is reacting to.
_FUNERAL_RIPPLE_HORIZON: int = 1


class FuneralAgent(AgentBase):
    """Emits one "Funeral attended" event per year when a non-pet loss
    has occurred this tick and no funeral has fired for the year yet."""

    name = "funeral"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        _ = rng_factory("funeral")  # reserved — keeps determinism contract honest

        if world.schema_version >= 2:
            # A loss label alone could mean money, a breakup, or generic
            # narration. Only a concrete recorded grief reaction to the death
            # of a known human supplies a legitimate funeral cause.
            if any(ev.year == year and "funeral" in ev.tags for ev in world.event_log):
                return []
            actor = world.protagonist_id
            for index, ev in enumerate(world.event_log):
                if (ev.year != year or ev.origin != "agent:grief"
                        or "loss" not in ev.tags or "grief" not in ev.tags
                        or "pet" in ev.tags or len(ev.involved) != 1):
                    continue
                person = world.characters.get(ev.involved[0])
                if person is None or person.id == actor or person.death_year != year - 1:
                    continue
                if world.graph.get(actor, person.id) is None and world.graph.get(person.id, actor) is None:
                    continue
                return [Event(
                    year=year, category="family", title="Funeral attended",
                    description=f"Attended the funeral of {person.name}.",
                    impacts={"mental_stability": _FUNERAL_MENTAL_DELTA},
                    tags=["funeral", "ritual"],
                    involved=[actor, person.id], actor_id=actor, cause_id=index,
                    ripple_horizon=_FUNERAL_RIPPLE_HORIZON, origin="agent:funeral",
                )]
            return []

        # Historical schema-1 replay: preserve the original ungrounded tag path.
        has_human_loss = False
        already_held = False
        for ev in world.event_log:
            if ev.year != year:
                continue
            tags = set(ev.tags)
            if "funeral" in tags:
                already_held = True
                break
            if "loss" in tags and "pet" not in tags:
                has_human_loss = True

        if already_held or not has_human_loss:
            return []

        return [Event(
            year=year,
            category="family",
            title="Funeral attended",
            description="The ritual itself: a service, a graveside, a wake.",
            impacts={"mental_stability": _FUNERAL_MENTAL_DELTA},
            tags=["funeral", "ritual"],
            ripple_horizon=_FUNERAL_RIPPLE_HORIZON, origin="agent:funeral",
        )]


__all__ = ["FuneralAgent"]
