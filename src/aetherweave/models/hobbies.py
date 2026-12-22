"""Hobby — recreational pursuit advanced by HobbyAgent."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Hobby(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    name: str
    engagement_level: float = Field(default=0.5, ge=0.0, le=1.0)
    years_practiced: int = Field(default=0, ge=0, le=100)


__all__ = ["Hobby"]
