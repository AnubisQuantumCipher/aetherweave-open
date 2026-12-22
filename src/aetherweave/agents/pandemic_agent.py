"""PandemicAgent — very rare worldwide pandemic slice of the per-year tick.

When no pandemic is active, each tick rolls a 0.5% probability of starting
one. A new pandemic samples a 2-5 year duration and 0.3-0.8 severity, then
snapshots itself onto ``world.pandemic_state``. While active each tick
emits a ``category='world'`` Event ("Pandemic year N") and bumps the
protagonist's ``stress_load`` while dragging ``world_econ_mood`` down,
both scaled by severity. When the duration elapses the agent clears
``pandemic_state`` and emits a closing "Pandemic ends" event.

Determinism: every random draw routes through ``rng_factory("pandemic")``
so a replay at the same seed reproduces the same epoch + arc.

Order: registered alongside WorldAgent's macro slice — the pandemic_state
key on WorldState is the authoritative source the UI and other agents
read, so PandemicAgent owns it exclusively.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# 0.5% per-year start probability. Across a 70-year life that lands at
# ~30% odds of seeing one pandemic — rare enough to feel real, not so
# rare it never fires.
_START_PROB: float = 0.005

_MIN_DURATION_YEARS: int = 2
_MAX_DURATION_YEARS: int = 5

_MIN_SEVERITY: float = 0.3
_MAX_SEVERITY: float = 0.8

# Per-year shock scales. A mid-severity (0.55) pandemic adds ~0.055 to
# stress_load and drags world_econ_mood by ~0.165 — measurable but
# bounded by the 0..1 / -1..1 clamps below.
_STRESS_SHOCK_SCALE: float = 0.10
_ECON_SHOCK_SCALE: float = 0.30
_ECON_BOUND: float = 0.9


class PandemicAgent(AgentBase):
    """Owns ``world.pandemic_state`` and the during-pandemic shocks.

    Holds no instance state — the canonical snapshot lives on the
    WorldState so save/load round-trips preserve the active arc.
    """

    name = "pandemic"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("pandemic")

        # Already mid-pandemic: advance the arc.
        if world.pandemic_state is not None:
            return self._advance(world, year)

        # Idle: roll the rare start gate.
        if rng.random() >= _START_PROB:
            return []

        duration = rng.randint(_MIN_DURATION_YEARS, _MAX_DURATION_YEARS)
        severity = rng.uniform(_MIN_SEVERITY, _MAX_SEVERITY)
        world.pandemic_state = {
            "started": year,
            "duration": duration,
            "severity": severity,
        }
        return self._yearly_event(world, year, year_index=1, severity=severity)

    def _advance(self, world: WorldState, year: int) -> list[Event]:
        """Either emit the in-progress yearly event or close the arc."""
        snapshot = world.pandemic_state
        # _advance is only called when pandemic_state is not None.
        assert snapshot is not None
        started = int(snapshot["started"])
        duration = int(snapshot["duration"])
        severity = float(snapshot["severity"])

        elapsed = year - started  # 0 the year it started, 1 the next, ...

        if elapsed >= duration:
            world.pandemic_state = None
            return [Event(
                year=year,
                category="world",
                title="Pandemic ends",
                description=(
                    f"After {duration} years, the pandemic recedes. "
                    "Restrictions lift, normalcy returns in fits and starts."
                ),
                tags=["pandemic", "world", "end"],
                ripple_horizon=2, origin="agent:pandemic",
            )]

        year_index = elapsed + 1
        return self._yearly_event(world, year, year_index=year_index, severity=severity)

    @staticmethod
    def _yearly_event(world: WorldState, year: int, *, year_index: int, severity: float) -> list[Event]:
        """Apply per-year shocks + emit the canonical 'Pandemic year N' event."""
        prot = world.protagonist()
        stress_bump = _STRESS_SHOCK_SCALE * severity
        econ_drag = _ECON_SHOCK_SCALE * severity

        prot.health.stress_load = max(0.0, min(1.0, prot.health.stress_load + stress_bump))
        world.world_econ_mood = max(
            -_ECON_BOUND, min(_ECON_BOUND, world.world_econ_mood - econ_drag)
        )

        return [Event(
            year=year,
            category="world",
            title=f"Pandemic year {year_index}",
            description=(
                f"A worldwide pandemic enters year {year_index}. "
                f"Severity {severity:.2f} grinds against work, travel, and trust."
            ),
            impacts={"stress_load": stress_bump, "world_econ_mood": -econ_drag},
            tags=["pandemic", "world"],
            ripple_horizon=2, origin="agent:pandemic",
        )]


__all__ = ["PandemicAgent"]
