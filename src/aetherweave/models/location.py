"""Location — registry entry consumed by RelocationAgent + income-cost rules."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Location(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    name: str
    type: str = "city"
    opportunity_score: float = Field(default=0.5, ge=0.0, le=1.0)
    cost_of_living: float = Field(default=1.0, ge=0.0, le=10.0)


__all__ = ["Location"]
