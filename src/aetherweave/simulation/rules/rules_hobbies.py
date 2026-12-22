"""Pure hobby-engagement & stress-relief rules.

Engagement drifts year over year as a function of personality and
tenure: neurotic practitioners disengage faster, while seasoned
practitioners develop habit-buffered attachment that slows decay.
Stress relief from a hobby session scales with how engaged the
person currently is.
"""
from __future__ import annotations

import math


def engagement_drift(
    current: float,
    neuroticism: float,
    years_practiced: int,
) -> float:
    """Advance hobby engagement one tick.

    High neuroticism accelerates disengagement; long tenure dampens it
    via a logarithmic habit term. Returns engagement clamped to [0, 1].
    """
    habit_buffer = math.log1p(max(0, years_practiced)) * 0.012
    drift = -0.06 * neuroticism + habit_buffer
    new_engagement = current + drift
    if new_engagement < 0.0:
        return 0.0
    if new_engagement > 1.0:
        return 1.0
    return new_engagement


def stress_relief_for_hobby(
    engagement: float,
    base_relief: float,
) -> float:
    """Compute stress relief delivered by one hobby session.

    Linearly scales the base relief by current engagement (clamped to
    [0, 1] before scaling) so that a disengaged hobbyist gets near-zero
    relief while a fully engaged one gets the full base amount.
    """
    if engagement < 0.0:
        eng = 0.0
    elif engagement > 1.0:
        eng = 1.0
    else:
        eng = engagement
    return base_relief * eng


__all__ = ["engagement_drift", "stress_relief_for_hobby"]
