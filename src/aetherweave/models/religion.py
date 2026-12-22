"""Religion — faith identity registry consulted by ReligionAgent.

Characters attach via Character.religion_id (None = secular).
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Religion(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    name: str
    devotion_required: float = Field(default=0.5, ge=0.0, le=1.0)
    tags: list[str] = Field(default_factory=list)


__all__ = ["Religion"]
