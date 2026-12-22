"""Aspiration — long-arc personal goal tracked by AspirationAgent.

Distinct from the legacy Character.goals list[str]; both surfaces coexist.

Milestone trees: an aspiration may decompose into an ordered list of
sub-goals (milestones) defined in the catalog. The persisted Aspiration
records which milestone ids have been reached in ``milestones_completed``
(append-only). Progress for a milestone aspiration is
``len(milestones_completed) / total_milestones`` — the catalog holds the
milestone definitions; the Character only stores the completion latch so
old saves load without a schema bump (the field defaults to empty).
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Aspiration(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    title: str
    target_year: int = 0
    progress: float = Field(default=0.0, ge=0.0, le=1.0)
    achieved: bool = False
    # Ordered ids of milestones reached so far (append-only). Empty for
    # single-bar aspirations and for milestone aspirations not yet started.
    milestones_completed: list[str] = Field(default_factory=list)


__all__ = ["Aspiration"]
