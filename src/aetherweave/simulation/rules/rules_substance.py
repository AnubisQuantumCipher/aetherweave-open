"""Pure substance-severity dynamics + withdrawal rules.

Severity is a [0, 1] scalar tracking how entrenched a substance pattern is.
Stress raises it, recovery dampens its growth, and withdrawal relief is the
non-negative ease that accumulates once a person has been clean a while.
"""
from __future__ import annotations

import math


def severity_step(current: float, stress_load: float, in_recovery: bool) -> float:
    """Advance severity one tick.

    Stress pushes severity up; recovery halves the growth and adds a small
    drain. Result is clamped to [0, 1].
    """
    growth = 0.06 * stress_load + 0.015
    if in_recovery:
        growth = growth * 0.5 - 0.02
    new = current + growth
    if new < 0.0:
        return 0.0
    if new > 1.0:
        return 1.0
    return new


def withdrawal_relief(current: float, days_clean: int) -> float:
    """Relief accumulated by staying clean — saturating, always >= 0.

    Zero on day zero; approaches `current` asymptotically as days_clean grows.
    """
    if days_clean <= 0 or current <= 0.0:
        return 0.0
    return current * (1.0 - math.exp(-days_clean / 30.0))
