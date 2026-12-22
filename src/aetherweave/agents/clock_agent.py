"""ClockAgent — visible countdowns that make dread legible.

Owns ``WorldState.active_clocks``. Each year it (1) DERIVES clocks from
world state (a severe chronic condition spins up a "borrowed time" clock),
(2) DEFUSES a derived clock whose source has cleared, (3) TICKS every clock
down by one, (4) ANNOUNCES the alarm once when a clock crosses its critical
threshold, and (5) RESOLVES a clock that hits zero with a final beat.

A clock NEVER owns a consequence — biology still owns mortality, finances
still own bankruptcy. The clock only surfaces the approaching deadline so
the player feels it coming and can act. This is the Citizen Sleeper /
Blades-in-the-Dark tension: "dread, mystery, anticipation as it ticks."

Order: runs right after BiologyAgent so the chronic conditions it derives
from are fresh. Pure rules, no RNG (the derive + tick are deterministic
functions of state).
"""
from __future__ import annotations

import math

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Clock, Event, WorldState

# A chronic condition this severe spins up a borrowed-time clock.
_BORROWED_TIME_SEVERITY = 0.5
# Clock span (years) scales inversely with severity: a 0.5 condition gives
# ~13 years, a 0.9 gives ~5. ceil((1 - severity) * 16) + 3.
_BORROWED_TIME_SPAN_BASE = 16
_BORROWED_TIME_SPAN_MIN = 3
# The alarm shows when this few years remain.
_BORROWED_TIME_CRITICAL = 3


def _borrowed_time_span(severity: float) -> int:
    return max(_BORROWED_TIME_SPAN_MIN, math.ceil((1.0 - severity) * _BORROWED_TIME_SPAN_BASE) + _BORROWED_TIME_SPAN_MIN)


class ClockAgent(AgentBase):
    """Derives, ticks, and resolves the visible countdown clocks."""

    name = "clock"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        events: list[Event] = []

        clocks = list(world.active_clocks)
        existing_sources = {c.source for c in clocks}

        # 1) DERIVE — a severe chronic condition the worst one not already
        # tracked spins up a borrowed-time clock.
        severe = [
            c for c in prot.health.chronic_conditions
            if c.severity >= _BORROWED_TIME_SEVERITY
        ]
        for cond in severe:
            source = f"chronic:{cond.name}"
            if source in existing_sources:
                continue
            span = _borrowed_time_span(cond.severity)
            clocks.append(Clock(
                id=f"clock_{source}_{year}",
                name="Borrowed Time",
                description=(
                    f"After the {cond.name} diagnosis, {prot.name} can feel "
                    f"the years counting down."
                ),
                current=span,
                max=span,
                critical_threshold=_BORROWED_TIME_CRITICAL,
                source=source,
                started_year=year,
            ))
            existing_sources.add(source)

        # 2) DEFUSE — a derived clock whose source condition is gone (healed
        # / severity dropped) quietly stops ticking.
        live_sources = {f"chronic:{c.name}" for c in severe}
        survivors: list[Clock] = []
        for clock in clocks:
            if clock.source.startswith("chronic:") and clock.source not in live_sources:
                # The condition eased — the clock defuses without fanfare.
                continue
            survivors.append(clock)
        clocks = survivors

        # 3/4/5) TICK, ANNOUNCE, RESOLVE.
        kept: list[Clock] = []
        for clock in clocks:
            clock.current = max(0, clock.current - 1)
            if clock.current <= 0:
                events.append(Event(
                    year=year,
                    category="health",
                    title=f"The clock ran out: {clock.name}",
                    description=(
                        f"The countdown {clock.name.lower()} reached its end "
                        f"for {prot.name}."
                    ),
                    tags=["clock", "clock_resolved", "trauma", clock.source],
                    ripple_horizon=2,
                    impacts={"stress_load": 0.1},
                    origin="agent:clock",
                ))
                continue  # remove the resolved clock
            if clock.is_critical() and not clock.critical_announced:
                clock.critical_announced = True
                events.append(Event(
                    year=year,
                    category="decision",
                    title=f"The clock is running out: {clock.name}",
                    description=(
                        f"{clock.current} year(s) left on {clock.name.lower()}. "
                        f"{prot.name} can feel it."
                    ),
                    tags=["clock", "clock_critical", clock.source],
                    ripple_horizon=1,
                    impacts={"stress_load": 0.06},
                    origin="agent:clock",
                ))
            kept.append(clock)

        world.active_clocks = kept
        return events


__all__ = ["ClockAgent"]
