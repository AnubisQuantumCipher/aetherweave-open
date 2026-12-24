"""ConsequenceAgent — durable downstream effects of events ("ripples").

Most events do not end the year they happen. A firing carries career
embarrassment for years; a promotion buys professional capital that
compounds; a diagnosis leaves a persistent stress signature. This agent
owns that long tail.

Two responsibilities:

  1. Maintain ``world.active_ripples`` — a list of decaying effects.
     Each ripple carries a ``kind`` (event category), a ``valence``
     (signed magnitude in [-1, 1]), an ``origin_year``, a ``horizon``
     (max years it stays alive), and a ``decayed`` counter that
     monotonically increases each tick.

  2. Apply small biased adjustments to ``stress_load``,
     ``performance_score``, ``career.reputation_professional``, and the
     ``ReputationVector`` axes each tick, scaled by ``valence`` and a
     linear decay factor ``(1 - decayed/horizon)``.

Order in the Director's agent list matters: ConsequenceAgent should
run LAST so it sees every event the other agents (biology, career,
social, curator) emitted this tick. The Director's event-append loop
puts each agent's events into ``world.event_log`` immediately, so
``world.event_log`` filtered by ``ev.year == year`` is the
authoritative "events this tick" view by the time we run.

Determinism: this agent does no random draws — it's a deterministic
function of the world + the event log. We still accept ``rng_factory``
to match the LifeAgent protocol.
"""
from __future__ import annotations

from typing import Any

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, ReputationVector, WorldState


# Per-event-category default valence. Positive helps, negative hurts.
# Used when an event carries no explicit valence in its tags + impacts.
_CATEGORY_DEFAULT_VALENCE: dict[str, float] = {
    "health":   -0.25,  # most curated health events are setbacks
    "career":    0.10,  # neutral-positive baseline (most career events are mundane)
    "social":    0.05,
    "family":    0.15,  # family events skew positive on average
    "world":     0.00,
    "chaos":    -0.40,  # by definition disruptive
    "decision":  0.00,
}

# Tag-driven valence overrides — searched first; first match wins.
# Ordered by magnitude so a 'trauma'+'achievement' event reads negative
# (trauma dominates emotionally).
_TAG_VALENCE: tuple[tuple[str, float], ...] = (
    ("trauma",      -0.80),
    ("loss",        -0.65),
    ("scandal",     -0.60),
    ("fire",        -0.55),
    ("diagnosis",   -0.50),
    ("divorce",     -0.50),
    ("crime",       -0.70),
    ("achievement",  0.55),
    ("promo",        0.50),
    ("marriage",     0.65),
    ("hire",         0.30),
    ("pivot",        0.15),
    ("romance",      0.45),
)

# Per-ripple-kind weights on the persistent stat deltas. Each tuple is
# (stress_delta_per_unit_valence, perf_delta_per_unit_valence,
#  career_rep_delta_per_unit_valence). Negative valence flips signs.
#
# Note: stress_load is INVERSE-coded — a positive valence (good event)
# REDUCES stress. That's why the stress coefficient is negative for
# positive-valence kinds: we apply ``coef * valence``.
_RIPPLE_KIND_COEFS: dict[str, tuple[float, float, float]] = {
    "health":   (-0.030, 0.000, 0.000),   # health ripples hit stress hard
    "career":   (-0.010, 0.020, 0.030),   # career ripples shape performance + prof rep
    "social":   (-0.008, 0.005, 0.005),
    "family":   (-0.012, 0.000, 0.000),
    "world":    (-0.005, 0.005, 0.000),
    "chaos":    (-0.020, -0.010, -0.005),
    "decision": (-0.005, 0.005, 0.005),
}

# Reputation-axis updates per tag. Each entry maps a tag to a tuple of
# (axis, delta-per-unit-valence). Multiple tags compound additively.
_TAG_REPUTATION: dict[str, tuple[str, float]] = {
    "promo":       ("professional", 0.05),
    "achievement": ("professional", 0.04),
    "hire":        ("professional", 0.02),
    "fire":        ("professional", -0.06),
    "scandal":     ("social", -0.08),
    "trauma":      ("fulfillment", -0.05),
    "loss":        ("fulfillment", -0.04),
    "marriage":    ("social", 0.05),
    "romance":     ("social", 0.03),
    "divorce":     ("social", -0.04),
    "crime":       ("criminal_record", -0.10),
    "diagnosis":   ("fulfillment", -0.03),
}
# Criminal/legal events also touch the legal axis.
_LEGAL_TAGS: frozenset[str] = frozenset({"crime", "scandal"})


class ConsequenceAgent(AgentBase):
    """Owns ripple lifecycle + reputation drift.

    Runs LAST in the agent registration order so it sees every event
    emitted this tick. The Director appends agent events to
    ``world.event_log`` as they arrive, so a simple year filter on
    ``world.event_log`` yields the current-tick events.
    """

    name = "consequence"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        # 1. Apply existing ripples (uses the PREVIOUS state of decayed).
        self._apply_active_ripples(world, year)

        # 2. Age + prune.
        self._age_and_prune(world)

        # 3. Scan this-tick events; register new ripples + immediate rep drift.
        new_ripples = self._scan_and_register(world, year)
        world.active_ripples.extend(new_ripples)

        return []

    # ------------------------------------------------------------------
    # 1. Apply active ripples
    # ------------------------------------------------------------------

    def _apply_active_ripples(self, world: WorldState, year: int) -> None:
        """For each ripple, push small deltas to protagonist stats.

        Decay factor is linear: ``(1 - decayed / horizon)`` clamped to
        [0, 1]. A brand-new ripple (decayed=0) applies at full strength;
        a ripple at its last tick (decayed == horizon) applies at zero.
        """
        prot = world.protagonist()
        for ripple in world.active_ripples:
            horizon = max(1, int(ripple.get("horizon", 1)))
            decayed = int(ripple.get("decayed", 0))
            decay_factor = max(0.0, 1.0 - decayed / horizon)
            if decay_factor <= 0.0:
                continue
            kind = str(ripple.get("kind", "world"))
            valence = float(ripple.get("valence", 0.0))
            stress_c, perf_c, prof_c = _RIPPLE_KIND_COEFS.get(
                kind, _RIPPLE_KIND_COEFS["world"]
            )
            # Apply to health.stress_load (clamp via setter contract).
            prot.health.stress_load = max(
                0.0,
                min(1.0, prot.health.stress_load + stress_c * valence * decay_factor),
            )
            # Performance score — clamp [0, 1].
            prot.career.performance_score = max(
                0.0,
                min(
                    1.0,
                    prot.career.performance_score + perf_c * valence * decay_factor,
                ),
            )
            # Professional reputation — clamp [-1, 1].
            prot.career.reputation_professional = max(
                -1.0,
                min(
                    1.0,
                    prot.career.reputation_professional + prof_c * valence * decay_factor,
                ),
            )

    # ------------------------------------------------------------------
    # 2. Age + prune
    # ------------------------------------------------------------------

    @staticmethod
    def _age_and_prune(world: WorldState) -> None:
        """Increment ``decayed`` and drop ripples past their horizon.

        Spec contract: drop when ``decayed > horizon``. A ripple with
        horizon=2 lives through ticks decayed=0, 1, 2 (three applications
        at decreasing strength) and is dropped on the next increment.
        """
        surviving: list[dict[str, Any]] = []
        for ripple in world.active_ripples:
            ripple["decayed"] = int(ripple.get("decayed", 0)) + 1
            if ripple["decayed"] > int(ripple.get("horizon", 0)):
                continue
            surviving.append(ripple)
        world.active_ripples = surviving

    # ------------------------------------------------------------------
    # 3. Scan + register
    # ------------------------------------------------------------------

    def _scan_and_register(self, world: WorldState, year: int) -> list[dict[str, Any]]:
        """For each current-tick event with ripple_horizon > 0 register
        a ripple, and apply an immediate reputation-vector drift.

        Immediate reputation drift is INTENTIONALLY separate from the
        ripple mechanism — reputation is more of a 'first-impression
        memory' than an ongoing pressure, so we don't want it to
        compound over the ripple horizon.
        """
        prot = world.protagonist()
        new_ripples: list[dict[str, Any]] = []
        for ev in world.event_log:
            if ev.year != year:
                continue
            valence = self._infer_valence(ev)
            # Reputation hit fires regardless of ripple_horizon — even a
            # one-tick event leaves a mark.
            self._update_reputation(prot.reputation, ev, valence)
            # Decision-category events NEVER ripple — that's the 283fe9a
            # contract. Player-authored decisions land with horizon=0 by
            # construction, but catalog entries with category=decision
            # would otherwise default to horizon=3 and leak. Belt:
            # categorically skip ripple registration here.
            if ev.category == "decision":
                continue
            if ev.ripple_horizon <= 0:
                continue
            new_ripples.append({
                "origin_year": year,
                "horizon": int(ev.ripple_horizon),
                "kind": ev.category,
                "valence": valence,
                "decayed": 0,
            })
        return new_ripples

    @staticmethod
    def _infer_valence(ev: Event) -> float:
        """Pick the strongest tag valence, else fall back to the category
        default. Clamped to [-1.0, 1.0].
        """
        from aetherweave.simulation.personal_contracts import milestone_tags
        ev_tags = set(milestone_tags(ev))
        for tag, val in _TAG_VALENCE:
            if tag in ev_tags:
                return max(-1.0, min(1.0, val))
        base = _CATEGORY_DEFAULT_VALENCE.get(ev.category, 0.0)
        # Blend in a small impact-driven signal (perf up = positive).
        perf_signal = ev.impacts.get("performance_score", 0.0)
        stress_signal = ev.impacts.get("stress_load", 0.0)
        blended = base + 0.4 * perf_signal - 0.4 * stress_signal
        return max(-1.0, min(1.0, blended))

    @staticmethod
    def _update_reputation(rep: ReputationVector, ev: Event, valence: float) -> None:
        """Mutate the reputation vector based on event tags + categories.

        Pydantic's ``validate_assignment`` enforces the [-1, 1] bound, so
        we pre-clamp to be defensive and avoid raising on a borderline
        write.
        """
        from aetherweave.simulation.personal_contracts import milestone_tags
        for tag in milestone_tags(ev):
            axis_entry = _TAG_REPUTATION.get(tag)
            if axis_entry is None:
                continue
            axis_name, coef = axis_entry
            current = float(getattr(rep, axis_name))
            new = max(-1.0, min(1.0, current + coef))
            setattr(rep, axis_name, new)
        # Legal axis gets a small hit for any crime/scandal-tagged event,
        # proportional to valence (which is negative for those tags).
        if set(ev.tags) & _LEGAL_TAGS:
            current = float(rep.legal)
            rep.legal = max(-1.0, min(1.0, current + 0.08 * valence))
        # Category-level fulfillment drift: positive family/social events
        # raise fulfillment by a tiny amount each occurrence.
        if ev.category in {"family", "social"} and valence > 0:
            current = float(rep.fulfillment)
            rep.fulfillment = max(-1.0, min(1.0, current + 0.02 * valence))


__all__ = ["ConsequenceAgent"]
