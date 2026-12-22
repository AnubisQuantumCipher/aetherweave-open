"""Pure skill-learning rules.

Exponential approach-to-ceiling skill growth: each tick closes a fixed
fraction of the gap between current skill and the ceiling, scaled by
practice intensity. Promotion probability blends skill with tenure and
education, clamped to a sane upper bound so a single year is never a
near-certain promotion.
"""
from __future__ import annotations

import math


def tick_skill_exponential(
    current_skill: float,
    *,
    ceiling: float = 10.0,
    learning_rate: float = 0.08,
    practice_intensity: float = 1.0,
) -> float:
    """Advance a skill one tick toward `ceiling` via exponential approach.

    Formula: skill_new = ceiling - (ceiling - current_skill) * exp(-learning_rate * practice_intensity)

    Returns a float clamped to [0, ceiling]. Saturates at the ceiling and
    never regresses below zero. Practice intensity scales the per-tick
    fraction of the remaining gap that is closed.
    """
    gap = ceiling - current_skill
    skill_new = ceiling - gap * math.exp(-learning_rate * practice_intensity)
    if skill_new < 0.0:
        return 0.0
    if skill_new > ceiling:
        return ceiling
    return skill_new


def skill_to_promotion_probability(
    skill: float,
    *,
    tenure_years: float,
    education_years: float,
    base_p: float = 0.03,
) -> float:
    """Convert skill + tenure + education into a per-year promotion probability.

    Monotonically non-decreasing in each of the three inputs. Clamped to
    [0, 0.3] so a single year never approaches certainty.
    """
    p = base_p + 0.018 * skill + 0.012 * tenure_years + 0.009 * education_years
    if p < 0.0:
        return 0.0
    if p > 0.3:
        return 0.3
    return p
