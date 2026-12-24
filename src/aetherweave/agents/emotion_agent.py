"""EmotionAgent — applies emotion impacts from this year's events, then
decays all axes toward zero.

Tick order
----------
This agent MUST run AFTER all event-producing agents (so it sees every
event from this year) and BEFORE NarrativeWeaver / CoherenceAgent (so
the weaver can read fresh dominant emotion for prose seasoning and the
SSOT projection sees current mood).

Concretely, registration in default_agents() places it AFTER
AchievementNotifierAgent (last event producer) and BEFORE MemoryAgent
won't matter — memory writes memories regardless. The weaver runs after
the full agent fan-out anyway.

What it does
------------
1. Scan ``world.event_log`` for events whose ``year == current_year``.
2. For each event, look up emotion impacts via a curated tag table:
   - Specific tags (``marriage``, ``funeral``, ``promo``, ``crime``,
     ``birth``, ``divorce``, etc.) carry hand-tuned per-axis deltas.
   - Category-level fallback for events without a matching tag.
3. Apply the merged delta to ``Character.emotions`` via
   ``apply_delta`` (which clamps per-axis to [-0.5, +0.5]).
4. Decay all 7 axes by ``EMOTION_DECAY_PER_YEAR`` (0.88).

What it does NOT do
-------------------
- Does NOT emit events. Emotions are state, not narrative.
- Does NOT touch NPC emotions. NPCs don't carry an emotional log; only
  the protagonist's mood gates agent behavior. (Future feature: NPC
  emotions for relationship modeling.)
- Does NOT read tags from authored events directly — author-mode
  patterns already carry impact dicts; this agent reads the EVENT's
  tags as the canonical signal so authored + agent-emitted events use
  the same vocabulary.

Determinism
-----------
The agent is pure-rules. No RNG, no LLM, no environment dependency.
Same event log → same emotion deltas. The ``rng_factory`` is called
exclusively to reserve the deterministic stream for future jitter.
"""
from __future__ import annotations

from typing import Iterable

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.models.emotion import EMOTION_DECAY_PER_YEAR


# Curated emotion impact table — keyed by event tags + categories.
#
# Picked by walking the existing event catalog + classifier patterns and
# annotating each canonical life event with a Plutchik-shaped reaction.
# Values are deliberately MODEST (most |delta| ≤ 0.4) so a single peak
# doesn't max out a single axis in one tick — accumulation across
# correlated events is what should drive a saturated emotion.
#
# Tag matching: ANY tag on an event that appears in this table
# contributes its deltas (additively). So an event tagged
# ['marriage', 'wedding'] picks up both rows. Unknown tags are ignored.
_TAG_IMPACTS: dict[str, dict[str, float]] = {
    # ---- Family / relationship positive ----
    "marriage":     {"joy": 0.40, "anticipation": 0.25, "sadness": -0.10},
    "wedding":      {"joy": 0.30, "anticipation": 0.15},
    "birth":        {"joy": 0.45, "anticipation": 0.20, "fear": 0.05},
    "child":        {"joy": 0.25, "anticipation": 0.10},
    "romance":      {"joy": 0.20, "anticipation": 0.15},
    "dating":       {"joy": 0.15, "anticipation": 0.10},
    "bonding":      {"joy": 0.20, "sadness": -0.05},
    "new_tie":      {"joy": 0.08, "anticipation": 0.05},
    "reconcile":    {"joy": 0.20, "sadness": -0.15, "anger": -0.20},

    # ---- Family / relationship negative ----
    "loss":         {"sadness": 0.45, "joy": -0.15, "fear": 0.10},
    "death":        {"sadness": 0.40, "fear": 0.15, "joy": -0.10},
    "funeral":      {"sadness": 0.35, "joy": -0.05},
    "grief":        {"sadness": 0.40, "anger": 0.10},
    "divorce":      {"sadness": 0.30, "anger": 0.25, "joy": -0.20, "disgust": 0.10},
    "dating_end":   {"sadness": 0.25, "anger": 0.05},
    "betrayal":     {"anger": 0.40, "disgust": 0.30, "sadness": 0.15, "joy": -0.10},
    "abandonment":  {"sadness": 0.40, "anger": 0.20, "fear": 0.20},

    # ---- Career — wins ----
    "promo":        {"joy": 0.30, "anticipation": 0.20, "surprise": 0.10},
    "hire":         {"joy": 0.20, "anticipation": 0.15},
    "achievement":  {"joy": 0.35, "anticipation": 0.10, "surprise": 0.10},
    "ribbon":       {"joy": 0.25},
    "award":        {"joy": 0.30, "surprise": 0.15, "anticipation": 0.10},

    # ---- Career — losses ----
    "fire":         {"sadness": 0.30, "anger": 0.20, "fear": 0.20, "joy": -0.15},
    "bankruptcy":   {"sadness": 0.35, "fear": 0.35, "anger": 0.15, "joy": -0.20},
    "failure":      {"sadness": 0.25, "anger": 0.15},
    "demoted":      {"sadness": 0.20, "anger": 0.20, "disgust": 0.10},

    # ---- Crime — actor side ----
    "crime":        {"fear": 0.20, "anger": 0.10, "joy": -0.05},
    "robbery":      {"fear": 0.30, "joy": 0.10, "anticipation": 0.10},
    "murder":       {"fear": 0.45, "disgust": 0.30, "sadness": 0.20, "anger": 0.10},
    "arson":        {"fear": 0.25, "anger": 0.30, "disgust": 0.10},
    "fraud":        {"fear": 0.20, "anticipation": 0.10},
    "trafficking":  {"fear": 0.30, "disgust": 0.25, "anger": 0.10},
    "trauma":       {"sadness": 0.30, "fear": 0.35, "anger": 0.20},

    # ---- Health ----
    "diagnosis":    {"sadness": 0.30, "fear": 0.40, "anger": 0.10},
    "diagnosed":    {"sadness": 0.30, "fear": 0.40, "anger": 0.10},
    "therapy":      {"sadness": -0.10, "joy": 0.05, "anger": -0.10, "anticipation": 0.05},
    "recovery":     {"joy": 0.20, "sadness": -0.15, "anticipation": 0.15},
    "accident":     {"fear": 0.30, "sadness": 0.15, "surprise": 0.20},

    # ---- World / chaos ----
    "pandemic":     {"fear": 0.30, "sadness": 0.20, "anger": 0.10},
    "war":          {"fear": 0.35, "anger": 0.30, "sadness": 0.20},
    "scandal":      {"fear": 0.25, "anger": 0.20, "disgust": 0.15},
    "viral":        {"joy": 0.25, "surprise": 0.30, "anticipation": 0.15},

    # ---- Identity / spirituality ----
    "cult_religious": {"joy": 0.20, "anticipation": 0.30, "surprise": 0.10},
    "founder":      {"joy": 0.20, "anticipation": 0.25},
    "religion":     {"joy": 0.10, "anticipation": 0.05},
    "apostasy":     {"sadness": 0.20, "anger": 0.15, "fear": 0.15},
    "ordination":   {"joy": 0.25, "anticipation": 0.20},

    # ---- Mafia / power ----
    "mafia":        {"fear": 0.20, "anticipation": 0.25, "anger": 0.10},
    "politics":     {"anticipation": 0.30, "fear": 0.10},
    "executive":    {"anticipation": 0.20, "joy": 0.10},

    # ---- Travel / move ----
    "move":         {"anticipation": 0.20, "surprise": 0.10, "fear": 0.10, "sadness": 0.10},
    "relocation":   {"anticipation": 0.20, "fear": 0.10},
    "cultural":     {"joy": 0.10, "anticipation": 0.05},

    # ---- Authored chaos catchall ----
    "authored":     {"surprise": 0.05},   # mild — most authored events also carry a more-specific tag
    "low_confidence_classification": {},  # explicit no-op so we don't double-count "authored"
}

# Stress → emotion coupling. Only stress ABOVE this floor tints mood —
# the baseline stress of ordinary life (~0.30) shouldn't paint every
# year fearful. Above it, the excess scales the negative-valence axes.
_STRESS_COUPLING_FLOOR: float = 0.45
_STRESS_TO_FEAR: float = 0.18
_STRESS_TO_SADNESS: float = 0.15
_STRESS_TO_ANGER: float = 0.10


# Category-level fallback — only used when no tag matched the curated
# table above. Keeps every event contributing SOMETHING to mood, so the
# vector responds even to small templated events.
_CATEGORY_FALLBACK: dict[str, dict[str, float]] = {
    "health":  {"fear": 0.05},
    "career":  {"anticipation": 0.05},
    "social":  {"joy": 0.05},
    "family":  {"joy": 0.03, "sadness": 0.03},
    "world":   {"surprise": 0.05},
    "chaos":   {"surprise": 0.15, "fear": 0.10},
    "decision":{"anticipation": 0.05},
}


class EmotionAgent(AgentBase):
    """Updates Character.emotions each tick from this year's events, then
    applies one year's exponential decay.
    """

    name = "emotion"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        # Reserve the deterministic stream — agent is pure-rules but
        # keeping the channel ensures future RNG-flavored jitter doesn't
        # collide with other agents.
        rng_factory("npc")  # piggyback on the npc category to avoid
                            # adding yet another RNGCategory literal
        prot = world.protagonist()

        # 1) Apply event impacts from this year's events.
        for ev in world.event_log:
            if ev.year != year:
                continue
            deltas = self._impacts_for(ev)
            if deltas:
                prot.emotions.apply_delta(deltas)

        # 2) Stress → emotion coupling. A high chronic stress_load (set by
        # StressAgent + CopingCascadeAgent earlier this tick) bleeds into
        # the negative-valence axes: fear, sadness, anger. The coupling is
        # gated above a baseline (_STRESS_COUPLING_FLOOR) so an ordinary
        # 0.3 stress level doesn't tint every mood — only genuine pressure
        # does. Bounded by the per-delta cap in apply_delta so even
        # max stress can't saturate the vector in one tick.
        stress = prot.health.stress_load
        if stress > _STRESS_COUPLING_FLOOR:
            over = stress - _STRESS_COUPLING_FLOOR  # in (0, 0.7]
            prot.emotions.apply_delta({
                "fear": over * _STRESS_TO_FEAR,
                "sadness": over * _STRESS_TO_SADNESS,
                "anger": over * _STRESS_TO_ANGER,
            })

        # 3) Decay all 7 axes by the per-year factor.
        prot.emotions.decay(EMOTION_DECAY_PER_YEAR)

        # No events emitted — emotion is state, not narrative.
        return []

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    @staticmethod
    def _impacts_for(event: Event) -> dict[str, float]:
        """Merge per-tag deltas into a single emotion-impact dict.

        Returns an empty dict when nothing in this event maps to an
        emotion (defensive — apply_delta tolerates empties).
        """
        merged: dict[str, float] = {}
        matched_any = False
        # Tag-level hits accumulate additively.
        from aetherweave.simulation.personal_contracts import milestone_tags
        for tag in milestone_tags(event):
            row = _TAG_IMPACTS.get(tag)
            if row is None:
                continue
            matched_any = True
            for axis, val in row.items():
                merged[axis] = merged.get(axis, 0.0) + val
        # Category fallback ONLY if no tag matched — keeps the per-tag
        # vocabulary authoritative.
        if not matched_any:
            row = _CATEGORY_FALLBACK.get(event.category)
            if row is not None:
                for axis, val in row.items():
                    merged[axis] = merged.get(axis, 0.0) + val
        return merged


__all__ = ["EmotionAgent"]
