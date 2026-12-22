"""SkillProgress — richer skill ladder coexisting with Character.skills dict.

SkillsAgent should mirror writes into both surfaces so legacy
simulation.rules.skills (which reads Character.skills[str -> float]) keeps
working unchanged.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class SkillProgress(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    skill: str
    level: float = Field(default=0.0, ge=0.0, le=10.0)
    ceiling: float = Field(default=10.0, ge=0.0, le=10.0)
    learning_rate: float = Field(default=0.08, ge=0.0, le=1.0)


__all__ = ["SkillProgress"]
