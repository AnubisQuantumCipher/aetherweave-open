"""StressAgent — CK3-style trait-congruence stress economy + mental break.

Each tick we scan the events emitted this year and ask: did they MATCH or
CLASH with the protagonist's personality? An achievement event is
congruent for a conscientious person and incongruent for someone who
disdains structure; a trauma event is incongruent for everyone (with a
neuroticism multiplier on the cost). The mismatch becomes a small
``stress_load`` delta.

When stress crosses 0.8 for three consecutive ticks, the agent emits a
Mental break event and appends a coping trait (drunkard / isolated /
workaholic) to ``Character.coping_traits``. When no events fire, stress
mean-reverts toward a baseline of 0.3.

Determinism: the coping-trait choice is drawn through
``rng_factory("stress")`` so a replay at the same seed picks the same
trait. Mean reversion + congruence math are pure deterministic functions
of the world.

Order: this agent reads ``world.event_log`` filtered by current year, so
it MUST run after the agents that emit those events (biology, career,
social, family, events_curator) and ideally BEFORE ConsequenceAgent so
its stress contribution stacks honestly with the ripple system.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, TraitVector, WorldState

# Categories we score for congruence. World/macro events don't have a
# personal-match concept — they hit everyone the same way.
_SCANNED_CATEGORIES: frozenset[str] = frozenset(
    {"career", "social", "family", "health", "chaos", "decision"}
)

# Tag groups. Each group projects onto a (trait, sign) so the
# congruence calculation is a uniform dot-product.
_ACHIEVEMENT_TAGS: frozenset[str] = frozenset({"achievement", "promo", "hire"})
_RISK_TAGS: frozenset[str] = frozenset({"risk", "adventure", "pivot"})
_TRAUMA_TAGS: frozenset[str] = frozenset({"trauma", "loss", "grief", "diagnosis"})

# Per-event stress delta scale. Tuned so a handful of clashing events a
# year shifts stress noticeably but not catastrophically.
_PER_EVENT_SCALE: float = 0.01

# Mean reversion: when the protagonist had ZERO scanned events this
# tick, pull stress_load toward this baseline by _MEAN_REVERT_RATE.
_BASELINE_STRESS: float = 0.30
_MEAN_REVERT_RATE: float = 0.015

# Mental-break threshold + streak length.
_BREAK_THRESHOLD: float = 0.8
_BREAK_STREAK: int = 3
_COPING_CHOICES: tuple[str, ...] = ("drunkard", "isolated", "workaholic")


def _congruence(traits: TraitVector, ev: Event) -> float:
    """Return signed match in [-1, +1] between personality and event.

    Sign convention: positive = event matches who the protagonist is
    (good for stress); negative = event clashes (bad for stress).

    - Achievement/promo events project onto +conscientiousness.
    - Risk/adventure events project onto +openness (fallback +risk_tolerance).
    - Trauma/loss events are intrinsically negative, scaled by
      (1 + neuroticism) so a neurotic person takes them harder.
    """
    ev_tags = set(ev.tags)
    if ev_tags & _TRAUMA_TAGS:
        # Trauma is always incongruent. Neuroticism deepens the wound;
        # a stoic (low neuroticism) takes it on the chin.
        # Map neuroticism (-2..+2) to a multiplier in [0.5, 1.5].
        n_unit = max(-1.0, min(1.0, traits.neuroticism / 2.0))
        mult = 1.0 + 0.5 * n_unit
        return max(-1.0, min(-0.0, -mult))
    if ev_tags & _ACHIEVEMENT_TAGS:
        # +cons → congruent, -cons → incongruent. Normalize -2..+2 → -1..+1.
        return max(-1.0, min(1.0, traits.conscientiousness / 2.0))
    if ev_tags & _RISK_TAGS:
        # Prefer openness if present (any nonzero value), fall back to
        # the legacy risk_tolerance axis. Both are -2..+2.
        axis = traits.openness if traits.openness != 0.0 else traits.risk_tolerance
        return max(-1.0, min(1.0, axis / 2.0))
    # Untagged scanned-category event: neutral congruence (no stress shift).
    return 0.0


class StressAgent(AgentBase):
    """Owns stress and a bounded streak persisted on the character."""

    name = "stress"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        current_events = [
            ev for ev in world.event_log
            if ev.year == year and ev.category in _SCANNED_CATEGORIES
        ]

        if current_events:
            delta = 0.0
            for ev in current_events:
                c = _congruence(prot.traits, ev)
                delta += _PER_EVENT_SCALE * (-c)
            new_stress = max(0.0, min(1.0, prot.health.stress_load + delta))
        else:
            # Mean reversion toward baseline when nothing personal happened.
            current = prot.health.stress_load
            new_stress = current + _MEAN_REVERT_RATE * (_BASELINE_STRESS - current)
            new_stress = max(0.0, min(1.0, new_stress))

        prot.health.stress_load = new_stress
        health = prot.health
        if health.stress_last_year != year:
            previous = health.stress_streak if health.stress_last_year == year - 1 else 0
            health.stress_streak = min(_BREAK_STREAK, previous + 1) if new_stress > _BREAK_THRESHOLD else 0
            health.stress_last_year = year

        events: list[Event] = []
        if health.stress_streak == _BREAK_STREAK and health.stress_last_break_year != year:
            rng = rng_factory("stress")
            coping = rng.choice(_COPING_CHOICES)
            # Dedup: a recurring break that lands the SAME coping trait
            # already carried does not stack a duplicate. Keeps
            # coping_traits set-like so the cost cascade isn't double-
            # counted and CopingCascadeAgent recovery is a true single
            # shed. A break that lands a NEW trait still adds it.
            if coping not in prot.coping_traits:
                prot.coping_traits.append(coping)
            health.stress_last_break_year = year
            events.append(Event(
                year=year,
                category="health",
                title="Mental break",
                description=(
                    f"After three years above the threshold, {prot.name} "
                    f"breaks. The new shape is '{coping}'."
                ),
                tags=["mental_break", "coping", coping],
                ripple_horizon=2, origin="agent:stress",
            ))
        return events

__all__ = ["StressAgent"]
