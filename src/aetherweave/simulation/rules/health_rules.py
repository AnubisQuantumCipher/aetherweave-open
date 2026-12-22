"""Pure health & biology rules (no side effects, deterministic given RNG)."""
from __future__ import annotations

import random

from aetherweave.models import HealthState


def apply_aging_and_lifestyle(
    health: HealthState,
    age: int,
    lifestyle: float,   # 0..1 (exercise, diet, substances inverse, etc.)
    social_support: float,  # 0..1 (relationships buffer)
    rng: random.Random,
) -> HealthState:
    """Yearly health tick. Returns a *new* HealthState (immutable-friendly)."""
    hs = health.model_copy(deep=True)

    # Stress compounds if high; eases with lifestyle + support
    stress_delta = (0.012 if age > 42 else 0.007) - (lifestyle * 0.018) - (social_support * 0.009)
    hs.stress_load = max(0.0, min(1.0, hs.stress_load + stress_delta))

    # Vitality age curve + mods
    age_pen = max(0.0, (age - 30) * 0.55 + max(0, age - 58) * 0.9)
    support_buf = social_support * 3.5
    life_buf = lifestyle * 5.0
    stress_pen = hs.stress_load * 11.0
    hs.vitality = max(4.0, min(100.0, 96.0 - age_pen + life_buf + support_buf - stress_pen + (rng.random() - 0.5) * 1.8))

    # Mental stability
    hs.mental_stability = max(8.0, min(100.0,
        hs.mental_stability - hs.stress_load * 2.2 + social_support * 3.0 + lifestyle * 1.6 + (rng.random() - 0.5) * 2.0))

    # Simple chronic risk (real logistic + genetics in Biology agent)
    if hs.stress_load > 0.72 and age > 38 and rng.random() < 0.07:
        # Would normally create a Condition and append
        pass

    return hs
