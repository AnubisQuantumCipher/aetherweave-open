"""SubstanceAgent — coping-trait-driven addiction/use slice of the per-year tick.

Coping traits (drunkard/isolated/workaholic) — usually emitted by
StressAgent's mental-break path — seed substance habits over time. Once
a habit exists its severity rides on the protagonist's stress_load:
quiet years let it ebb, hard years drive it toward crisis. Severity
above 0.7 emits a substance-crisis health event with a vitality hit.
Therapy-tagged events emitted by other agents this year apply a small
recovery nudge.

Pure rules: takes the world, returns Events, never touches I/O.
Determinism contract: every random draw goes through
``rng_factory("substance")``.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, SubstanceHabit, WorldState

# Coping trait -> substance the trait gravitates to. "isolated" maps to
# None because withdrawal isn't a substance habit per se — the trait
# just doesn't seed one, but the dict keeps the mapping explicit so a
# future audit can read what each trait does at a glance.
_COPING_TO_SUBSTANCE: dict[str, str | None] = {
    "drunkard": "alcohol",
    "isolated": None,
    "workaholic": "stimulants",
}

# Per-year probability of a coping trait seeding its substance habit.
_HABIT_SPAWN_PROB: float = 0.20

# Severity dynamics. Each tick severity drifts by stress_load * scale,
# bounded to [0, 1]. Crisis fires above _CRISIS_THRESHOLD; a therapy
# event this year nudges every active habit down by _THERAPY_RELIEF.
_STRESS_TO_SEVERITY_SCALE: float = 0.01
_CRISIS_THRESHOLD: float = 0.7
_THERAPY_RELIEF: float = 0.05


class SubstanceAgent(AgentBase):
    """Owns substance-habit lifecycle: spawn, severity drift, crisis, recovery.

    Tick order:
      1. For each coping trait without a matching active habit, roll a
         20% chance per year to spawn the corresponding SubstanceHabit.
      2. For each active habit, drift severity by stress_load.
      3. Apply therapy recovery for any therapy-tagged event this year.
      4. Emit a Substance crisis event for any habit whose severity
         exceeds 0.7 (after drift + recovery).
    """

    name = "substance"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        rng = rng_factory("substance")

        active_substances = {h.substance for h in prot.substances if not h.in_recovery}

        for trait in prot.coping_traits:
            substance = _COPING_TO_SUBSTANCE.get(trait)
            if substance is None or substance in active_substances:
                continue
            if rng.random() < _HABIT_SPAWN_PROB:
                prot.substances.append(SubstanceHabit(
                    substance=substance,
                    severity=0.1,
                    started_year=year,
                ))
                active_substances.add(substance)

        stress = prot.health.stress_load
        for habit in prot.substances:
            new_sev = habit.severity + _STRESS_TO_SEVERITY_SCALE * stress
            habit.severity = max(0.0, min(1.0, new_sev))

        therapy_this_year = any(
            ev.year == year and "therapy" in ev.tags
            for ev in world.event_log
        )
        if therapy_this_year:
            for habit in prot.substances:
                habit.severity = max(0.0, habit.severity - _THERAPY_RELIEF)

        events: list[Event] = []
        for habit in prot.substances:
            if habit.severity > _CRISIS_THRESHOLD:
                events.append(Event(
                    year=year,
                    category="health",
                    title="Substance crisis",
                    description=(
                        f"{prot.name}'s {habit.substance} habit "
                        f"(severity {habit.severity:.2f}) tips into crisis."
                    ),
                    impacts={"vitality": -3.0},
                    tags=["substance", "crisis", "trauma"],
                    ripple_horizon=4, origin="agent:substance",
                ))
        return events


__all__ = ["SubstanceAgent"]
