"""SubstanceHabit — addiction / use record managed by SubstanceAgent."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class SubstanceHabit(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    substance: str
    severity: float = Field(default=0.0, ge=0.0, le=1.0)
    started_year: int = 0
    in_recovery: bool = False


__all__ = ["SubstanceHabit"]
