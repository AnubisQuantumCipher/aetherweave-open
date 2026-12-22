"""Pure career/economy rules."""
from __future__ import annotations

import random

from aetherweave.models.career import CareerState


def compute_performance_and_outcome(
    career: CareerState,
    econ_mood: float,
    skill_match: float,
    discipline: float,
    network: float,
    rng: random.Random,
) -> tuple[float, str]:
    """Returns (performance 0-1, outcome_kind)."""
    base = (skill_match * 0.42 + discipline * 0.28 + network * 0.18 + (career.human_capital / 110.0) * 0.12)
    perf = max(0.08, min(0.97, base * (1.0 + econ_mood * 0.22) + (rng.random() - 0.5) * 0.11))
    kind = "flat"
    if perf > 0.79 and career.performance_score > 0.68:
        kind = "promo_streak"
    elif perf < 0.29:
        kind = "underperforming"
    return perf, kind
