"""TherapyAgent — probabilistic therapy uptake when the protagonist is
stressed or mentally struggling.

Gate: each tick, if ``stress_load > 0.5`` OR ``mental_stability < 40``,
roll a per-year probability of starting therapy. Base 30%, modified by
openness + conscientiousness (each adds 5%/trait-unit on the -2..+2
scale; clamped to [0, 1]). On hit, emit a health Event tagged
``["therapy", "recovery"]`` with impacts that nudge stress down and
mental_stability up — the engine's ``apply_event_impacts`` pipeline
writes the deltas, and SubstanceAgent picks up the ``therapy`` tag to
ease any active habit's severity that same tick.

Pure rules: takes the world, returns Events, never touches I/O.
Determinism contract: every random draw goes through
``rng_factory("therapy")``.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# Gate thresholds — either condition opens the probability door.
_STRESS_GATE: float = 0.5
_MENTAL_GATE: float = 40.0

# Fog of Self: a protagonist who over-believes their grip (positive
# "control" divergence) under-reports stress TO THEMSELVES — so they don't
# seek help even when truly straining. The control delusion suppresses
# felt-stress and inflates felt-stability by these factors. Tuned modest so
# a SEVERELY breaking person (very high stress / very low stability) still
# trips the gate — it's the deniable, mid-range distress that gets ignored.
_FELT_STRESS_SUPPRESS: float = 0.30
_FELT_MENTAL_INFLATE: float = 15.0

# Base 30% per-year uptake when the gate is open. Openness and
# conscientiousness each shift the probability by 5% per trait unit
# (traits are on a -2..+2 scale, so a maxed-out personality lands at
# 50% and an opposite one at 10%). Clamped to [0, 1] so future trait
# rescaling can't push probability out of range.
_BASE_PROB: float = 0.30
_TRAIT_COEF: float = 0.05

# Impacts applied via the engine's ``apply_event_impacts`` pipeline.
# Negative stress + positive mental_stability is the canonical pairing
# for a recovery-tagged event.
_STRESS_DELTA: float = -0.10
_MENTAL_DELTA: float = 2.0


class TherapyAgent(AgentBase):
    """Owns probabilistic therapy uptake.

    On tick:
      1. Read protagonist stress_load and mental_stability.
      2. If neither gate is met, emit nothing.
      3. Otherwise roll a trait-modified probability; on hit, emit a
         ``"Started therapy"`` health Event with stress + mental_stability
         impacts and tags ``["therapy", "recovery"]``.
    """

    name = "therapy"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("therapy")
        prot = world.protagonist()
        health = prot.health

        # The gate reads FELT state, not true state. A self-deluded
        # protagonist (over-believes their control) feels less stressed and
        # more stable than they are, so the gate stays shut — they skip help
        # and forfeit therapy's real stress/mental relief. Zero fog → felt ==
        # true, so this is backward-compatible with the un-fogged baseline.
        from aetherweave.agents.fog_of_self import axis_divergences

        control_delusion = max(0.0, axis_divergences(prot).get("control", 0.0))
        felt_stress = health.stress_load - control_delusion * _FELT_STRESS_SUPPRESS
        felt_mental = health.mental_stability + control_delusion * _FELT_MENTAL_INFLATE

        gate_open = felt_stress > _STRESS_GATE or felt_mental < _MENTAL_GATE
        if not gate_open:
            return []

        traits = prot.traits
        prob = _BASE_PROB + _TRAIT_COEF * (traits.openness + traits.conscientiousness)
        # Emotion gate: high sadness or fear meaningfully boosts the
        # probability of seeking therapy this year — these are the
        # emotional contexts in which people actually reach out. Anger
        # paradoxically lowers it (people often refuse therapy when
        # they feel anger is justified). Bounded so the modifier alone
        # can never push past +/-0.30.
        emo = prot.emotions
        emo_bonus = (emo.sadness + emo.fear) * 0.20 - emo.anger * 0.15
        prob = max(0.0, min(1.0, prob + emo_bonus))

        if rng.random() >= prob:
            return []

        return [Event(
            year=year,
            category="health",
            title="Started therapy",
            description=(
                f"{prot.name} starts therapy — weekly sessions to ease "
                f"the load."
            ),
            impacts={"stress_load": _STRESS_DELTA, "mental_stability": _MENTAL_DELTA},
            tags=["therapy", "recovery"],
            ripple_horizon=3, origin="agent:therapy",
        )]


__all__ = ["TherapyAgent"]
