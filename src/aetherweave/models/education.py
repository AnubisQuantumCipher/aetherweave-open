"""EducationRecord — schooling history feeding EducationAgent.

Mirrors FinancesState.education_years to keep the Mincer wage tick coherent.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class EducationRecord(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    years_attended: int = Field(default=0, ge=0, le=25)
    highest_degree: str = ""
    gpa: float = Field(default=0.0, ge=0.0, le=4.0)
    schools: list[str] = Field(default_factory=list)
    # None marks an unknown legacy decision, not an affirmative enrollment.
    college_enrolled: bool | None = None
    graduate_enrolled: bool | None = None
    college_years: int | None = Field(default=None, ge=0, le=4)
    graduate_years: int | None = Field(default=None, ge=0, le=4)


__all__ = ["EducationRecord"]
