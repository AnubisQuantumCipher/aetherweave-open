"""EmotionVector — 7-emotion mood state on every Character.

Inspired by Sims 4's emotion system, but mechanized atop AetherWeave's
deterministic agent pipeline. Each axis ∈ [0, 1] where 0 = absent, 1 =
overwhelming. Decays exponentially per year; events apply curated deltas
through ``EmotionAgent``. Read by dating/therapy/social/crime agents to
gate behaviors so mood actually shapes a tick rather than just decorating
narration.

This is intentionally separate from HealthState.stress_load:

  - stress_load   — generic load accumulator, 0..1, fed by life events
  - mental_stability — long-arc cognitive coherence, 0..100, slow-moving
  - emotion       — 7 fast-moving feelings that shift each year and gate
                    which AGENTS even fire this tick

The 7 axes follow Plutchik's primary emotions (joy/sadness/anger/fear/
disgust/surprise/anticipation) — chosen because the field has settled on
this list for decades and it covers every authored-mode pattern domain
AetherWeave already supports.

Determinism: EmotionVector is a pure pydantic model. All decay /
application logic is deterministic. Decay rate is class-level constant
so reruns reproduce.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

# Per-year exponential decay factor. Survive ~1/3 → ~0.001 after 5 years
# of no reinforcement (0.88^5 = 0.527; 0.88^10 = 0.279). Tuned so a single
# overwhelming event echoes for a few years but doesn't dominate the rest
# of life. Mirrors the half-life logic in MemoryAgent (10yr) but faster.
EMOTION_DECAY_PER_YEAR: float = 0.88

# Floor below which an emotion clamps to 0 — avoids dragging trailing
# 1e-9 values around the state forever.
EMOTION_EPSILON: float = 0.005

# Maximum delta any single event can push on a single axis. Keeps a
# catastrophic event from saturating the whole vector to 1.0 in one shot.
EMOTION_DELTA_CAP: float = 0.5

_AXES: tuple[str, ...] = (
    "joy",
    "sadness",
    "anger",
    "fear",
    "disgust",
    "surprise",
    "anticipation",
)


class EmotionVector(BaseModel):
    """7-axis Plutchik emotion vector. Every Character carries one.

    Field default = 0.0 everywhere — a fresh character starts emotionally
    neutral. Events push deltas in; ``decay()`` pulls them back toward 0
    each year so a single peak doesn't echo forever.
    """

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    joy: float = Field(default=0.0, ge=0.0, le=1.0)
    sadness: float = Field(default=0.0, ge=0.0, le=1.0)
    anger: float = Field(default=0.0, ge=0.0, le=1.0)
    fear: float = Field(default=0.0, ge=0.0, le=1.0)
    disgust: float = Field(default=0.0, ge=0.0, le=1.0)
    surprise: float = Field(default=0.0, ge=0.0, le=1.0)
    anticipation: float = Field(default=0.0, ge=0.0, le=1.0)

    @staticmethod
    def axes() -> tuple[str, ...]:
        """Stable axis ordering. Useful for serialization + iteration."""
        return _AXES

    def as_dict(self) -> dict[str, float]:
        """Return a fresh dict of all 7 axes — for sorting / max ops."""
        return {axis: float(getattr(self, axis)) for axis in _AXES}

    def apply_delta(self, deltas: dict[str, float]) -> None:
        """Add ``deltas`` (axis → signed float) onto the vector in place.

        Each delta is clamped to ``[-EMOTION_DELTA_CAP, +EMOTION_DELTA_CAP]``
        so one cataclysmic event can't drive any single axis to saturation
        in a single tick. Final values clamped to ``[0, 1]``.
        Unknown axes in ``deltas`` are silently ignored — keeps the lookup
        table tolerant of future axis additions.
        """
        for axis, raw in deltas.items():
            if axis not in _AXES:
                continue
            delta = max(-EMOTION_DELTA_CAP, min(EMOTION_DELTA_CAP, float(raw)))
            current = float(getattr(self, axis))
            new_val = max(0.0, min(1.0, current + delta))
            setattr(self, axis, new_val)

    def decay(self, rate: float = EMOTION_DECAY_PER_YEAR) -> None:
        """Apply one year's exponential decay in place.

        Each axis is multiplied by ``rate``; values below the epsilon
        floor are clamped to 0 so the state doesn't carry residue.
        """
        for axis in _AXES:
            current = float(getattr(self, axis))
            new_val = current * rate
            if new_val < EMOTION_EPSILON:
                new_val = 0.0
            setattr(self, axis, new_val)

    def dominant(self) -> tuple[str, float]:
        """Return ``(axis_name, intensity)`` of the strongest emotion.

        Ties are broken by the canonical axis order (joy first), so the
        result is deterministic regardless of dict iteration order. When
        every axis is 0.0, returns ``("neutral", 0.0)`` so the API never
        forces a caller to guess what zero means.
        """
        best_axis = "neutral"
        best_val = 0.0
        for axis in _AXES:
            val = float(getattr(self, axis))
            # Strict > preserves the canonical-axis tiebreaker — only flip
            # when the new value is genuinely larger.
            if val > best_val:
                best_axis = axis
                best_val = val
        return best_axis, best_val

    def total_intensity(self) -> float:
        """L1 sum across all axes — a measure of overall emotional
        activation. Used by ribbons + auditor balance checks."""
        return sum(float(getattr(self, axis)) for axis in _AXES)


__all__ = ["EmotionVector", "EMOTION_DECAY_PER_YEAR", "EMOTION_EPSILON", "EMOTION_DELTA_CAP"]
