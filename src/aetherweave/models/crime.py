"""CrimeRecord — one entry per criminal incident, appended by CrimeAgent."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class CrimeRecord(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    year: int
    kind: str
    severity: float = Field(default=0.5, ge=0.0, le=1.0)
    caught: bool = False
    sentence_years: int = Field(default=0, ge=0, le=50)


__all__ = ["CrimeRecord"]
