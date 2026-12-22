"""NewsItem — world-news headline appended by NewsAgent, read by NarrativeWeaver."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class NewsItem(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    year: int
    headline: str
    valence: float = Field(default=0.0, ge=-1.0, le=1.0)
    tags: list[str] = Field(default_factory=list)


__all__ = ["NewsItem"]
