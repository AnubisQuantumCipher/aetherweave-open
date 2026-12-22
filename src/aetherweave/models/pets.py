"""Pet — companion animal owned by PetAgent."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Pet(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    species: str
    name: str
    adopted_year: int
    bond_level: float = Field(default=0.5, ge=0.0, le=1.0)


__all__ = ["Pet"]
