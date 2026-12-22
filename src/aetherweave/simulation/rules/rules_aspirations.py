"""Pure multi-year aspiration progress math.

Aspirations accumulate progress as relevant year-events accrue toward a
required count. Progress is a monotonic ratio clamped to [0, 1]; an
aspiration is achieved once the ratio saturates at 1.0.
"""
from __future__ import annotations


def progress_step(current: float, year_events_count: int, required: int) -> float:
    """Advance aspiration progress by this year's matching event ratio.

    Adds ``year_events_count / required`` to ``current`` and clamps the
    result to [0, 1]. ``required <= 0`` short-circuits to 1.0 (a
    zero-effort aspiration is achieved on definition). Negative event
    counts are treated as zero — progress never regresses.
    """
    if required <= 0:
        return 1.0
    delta = max(0, year_events_count) / required
    nxt = current + delta
    if nxt < 0.0:
        return 0.0
    if nxt > 1.0:
        return 1.0
    return nxt


def achievement_threshold(progress: float) -> bool:
    """Return True iff progress has saturated the aspiration ceiling."""
    return progress >= 1.0


__all__ = ["progress_step", "achievement_threshold"]
