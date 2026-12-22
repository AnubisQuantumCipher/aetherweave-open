"""HabituationAgent — what the protagonist actually DID, not what they meant.

Long Live the Queen's most psychologically honest mechanic: a character
who keeps choosing cruel options ends up "AFFECTED BY CRUELTY" regardless
of how they justify it. This is the deeds ledger. Each year the agent
scans events explicitly attributed to this protagonist and increments behavioral-axis
counters from their tags — a permanent, append-only record of
pattern-of-behavior.

It is deliberately DISTINCT from karma:
  - karma is the authored moral tally and DECAYS toward zero (a sinner can
    repent, a saint can lapse). It's about intent + the running balance.
  - habituation never decays. It's the factual record of what was done.
    You can repent your karma; you can't un-rob the bank. The tombstone
    epitaph and the prestige/shadow ribbons read habituation, so a life of
    cruel deeds is remembered as cruel even if the final karma drifted back
    toward neutral.

Axes (Character.habituation keys):
  cruelty     — deliberately harming others (murder, assault, abuse,
                trafficking, blackmail, exposure-as-weapon)
  kindness    — helping others (charity, volunteer, rescue, altruism,
                reconcile, mentor)
  violence    — physical force (murder, assault, arson, holy_war)
  deceit      — dishonesty (fraud, embezzlement, scam, betrayal, blackmail)
  courage     — facing danger (rescue, heroism, adventure, risk)
  diligence   — sustained effort (promo, achievement, skill_milestone,
                aspiration milestone)
  indulgence  — self-gratification (substance, drunkard, gambling, binge)

Determinism: pure rules, no RNG. A replay at the same seed produces the
same ledger because the event log is deterministic.

Order: runs LATE (after every event-producing agent) so it sees the full
year. Placed next to EmotionAgent in the registry.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# Behavioral axis → the event tags that count as one deed on that axis.
# A single event can stamp multiple axes (a caught violent robbery is both
# violence and cruelty). Tags are matched against Event.tags.
_AXIS_TAGS: dict[str, frozenset[str]] = {
    "cruelty": frozenset({
        "murder", "assault", "abuse", "trafficking", "blackmail",
        "exposure", "incitement_violence", "mass_death",
    }),
    "kindness": frozenset({
        "charity", "altruism", "volunteer", "rescue", "reconcile",
        "mentor", "philanthropy",
    }),
    "violence": frozenset({
        "murder", "assault", "arson", "holy_war", "violence",
    }),
    "deceit": frozenset({
        "fraud", "embezzlement", "scam", "betrayal", "blackmail",
        "racketeering", "forgery",
    }),
    "courage": frozenset({
        "rescue", "heroism", "adventure", "risk", "martyr",
    }),
    "diligence": frozenset({
        "promo", "achievement", "skill_milestone", "milestone", "hire",
    }),
    "indulgence": frozenset({
        "substance", "crisis", "gambling", "binge", "hedonism",
    }),
}

# Axes whose accumulation is "shadow" (read by darker ribbons + epitaph)
# vs "prestige". Used only for the dominant-pattern helpers below.
_SHADOW_AXES = frozenset({"cruelty", "violence", "deceit", "indulgence"})


class HabituationAgent(AgentBase):
    """Accumulates the deeds ledger from each year's events."""

    name = "habituation"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        ledger = dict(prot.habituation)
        changed = False
        for ev in world.event_log:
            if ev.year != year or ev.actor_id != prot.id or ev.category == "decision":
                continue
            tags = set(ev.tags)
            for axis, axis_tags in _AXIS_TAGS.items():
                if tags & axis_tags:
                    ledger[axis] = ledger.get(axis, 0) + 1
                    changed = True
        if changed:
            prot.habituation = ledger
        # Ledger is silent state — no events emitted.
        return []


def dominant_habituation(habituation: dict[str, int]) -> tuple[str, int]:
    """Return (axis, count) of the most-practiced behavior. Ties broken by
    axis-name order for determinism. ('none', 0) when the ledger is empty."""
    best_axis = "none"
    best_count = 0
    for axis in sorted(_AXIS_TAGS.keys()):
        count = habituation.get(axis, 0)
        if count > best_count:
            best_axis = axis
            best_count = count
    return best_axis, best_count


def is_shadow_axis(axis: str) -> bool:
    return axis in _SHADOW_AXES


__all__ = ["HabituationAgent", "dominant_habituation", "is_shadow_axis"]
