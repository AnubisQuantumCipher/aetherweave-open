"""Clock — a visible, ticking countdown (Citizen Sleeper / Blades clocks).

Most of AetherWeave's timers are invisible: the secrets-discovery roll, the
ripple horizon, the Gompertz hazard. A Clock is the opposite — a countdown
the protagonist can SEE, ticking down toward something they dread, which is
exactly what creates Blades-in-the-Dark tension ("dread, mystery,
anticipation as it ticks along"). It is a pure DREAD LAYER: a clock never
owns a consequence — biology still owns mortality, finances still own
bankruptcy — it only makes the approaching deadline legible so the player
feels it coming and can act against it.

Derived deterministically from world state by ClockAgent (e.g. a severe
chronic condition spins up a "borrowed time" clock). World-level state on
``WorldState.active_clocks`` so it never collides with character-level
ledgers (aspirations / habituation / qualities).
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Clock(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    id: str
    name: str
    description: str
    current: int = Field(ge=0)        # years remaining (ticks down to 0)
    max: int = Field(ge=1)            # the clock's full span
    critical_threshold: int = Field(ge=0)  # current <= this → the alarm shows
    source: str                       # what spun it up (e.g. "chronic:autoimmune flare")
    started_year: int
    # One-shot latch so the "the clock is running out" beat fires once.
    critical_announced: bool = False

    def is_critical(self) -> bool:
        return self.current <= self.critical_threshold


__all__ = ["Clock"]
