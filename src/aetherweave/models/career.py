"""CareerState, Occupation, and basic economy models."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class Occupation(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    title: str
    sector: Literal["trades", "service", "tech", "finance", "arts", "academia", "healthcare", "entrepreneur", "none"] = "none"
    income: float = 0.0
    prestige: float = 0.0  # social/professional signal


class CareerEvent(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    year: int
    kind: str  # "hire", "promo", "fire", "pivot", "raise", "failure"
    title: str
    delta_wealth: float = 0.0
    delta_reputation: float = 0.0
    notes: str = ""


class CareerState(BaseModel):
    """Job, performance, human capital, professional reputation."""

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    current_occupation: Optional[Occupation] = None
    history: list[CareerEvent] = Field(default_factory=list)
    human_capital: float = Field(default=35.0, ge=0.0, le=120.0)  # education + broad capability proxy
    performance_score: float = Field(default=0.55, ge=0.0, le=1.0)  # last period normalized
    reputation_professional: float = Field(default=0.0, ge=-1.0, le=1.0)

    def apply_performance(self, econ_mood: float, skill_match: float, discipline: float, network: float, rng: float) -> tuple[float, str]:
        """Returns (new_performance, outcome_kind). Pure rules."""
        base = (skill_match * 0.45 + discipline * 0.30 + network * 0.15 + (self.human_capital / 100.0) * 0.10)
        perf = max(0.05, min(0.98, base * (1.0 + econ_mood * 0.25) + (rng - 0.5) * 0.12))
        kind = "flat"
        if perf > 0.82 and self.performance_score > 0.70:
            kind = "promo"
        elif perf < 0.32:
            kind = "struggle"
        self.performance_score = perf
        return perf, kind