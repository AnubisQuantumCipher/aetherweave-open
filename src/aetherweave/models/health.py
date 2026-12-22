"""HealthState, Condition, and basic biology models."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Condition(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    name: str
    severity: float = Field(ge=0.0, le=1.0)  # 0=mild/manageable, 1=severe
    onset_year: int
    chronic: bool = True
    treatable: bool = True
    notes: str = ""


class HealthState(BaseModel):
    """Core physical + mental health. Compounding is the point."""

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    vitality: float = Field(default=85.0, ge=0.0, le=100.0)
    mental_stability: float = Field(default=80.0, ge=0.0, le=100.0)
    chronic_conditions: list[Condition] = Field(default_factory=list)
    stress_load: float = Field(default=0.15, ge=0.0, le=1.0)  # accumulator
    trauma_load: float = Field(default=0.0, ge=0.0, le=1.0)
    genetic_risks: dict[str, float] = Field(default_factory=dict)  # e.g. {"cardio": 0.35}
    last_check_year: int = 0
    # A bounded streak plus its year captures exactly the relevant history.
    stress_streak: int = Field(default=0, ge=0, le=3)
    stress_last_year: int | None = None
    stress_last_break_year: int | None = None

    def effective_vitality(self, age: int, lifestyle_mod: float = 0.0, support_mod: float = 0.0) -> float:
        """Age curve + lifestyle + support - chronic penalty - stress."""
        base = 100.0 - max(0, (age - 28) * 0.65)
        chronic_pen = sum(c.severity * (12 if c.chronic else 5) for c in self.chronic_conditions)
        stress_pen = self.stress_load * 18.0
        v = base + lifestyle_mod * 12.0 + support_mod * 8.0 - chronic_pen - stress_pen
        return max(5.0, min(100.0, v))

    def apply_year(self, age: int, lifestyle: float, support: float, rng_factor: float) -> HealthState:
        """Called by Biology agent / rules each year. Compounds."""
        hs = self.model_copy(deep=True)
        # Slow natural drift + lifestyle
        hs.stress_load = max(0.0, min(1.0, hs.stress_load + (0.008 if age > 45 else 0.003) - lifestyle * 0.01))
        # Trauma slowly eases with support/time
        hs.trauma_load = max(0.0, min(1.0, hs.trauma_load * 0.96 - support * 0.008))

        # Age acceleration of decline
        if age > 55:
            hs.vitality = max(5.0, hs.vitality - (0.6 + (age - 55) * 0.03) * (1.0 + hs.stress_load * 0.5))
        elif age > 35:
            hs.vitality = max(10.0, hs.vitality - 0.35 * (1.0 + hs.stress_load * 0.3))

        # Mental stability
        hs.mental_stability = max(10.0, min(100.0, hs.mental_stability - hs.stress_load * 1.8 + support * 2.2 + lifestyle * 1.1))

        # Occasional new chronic from stress + age + genetics (Phase 1 simple)
        # Real version lives in Biology agent with proper logistic rolls.
        return hs