"""Pre-simulated world history models — the world's backdrop before birth.

These are the durable, serializable records (figures, events, ancestry)
attached to ``WorldState.world_history``. The deterministic GENERATOR that
builds them lives in ``aetherweave.simulation.prehistory`` — models here,
logic there, so the models package stays import-cycle-free.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .traits import TraitVector


class HistoricalFigure(BaseModel):
    """A named notable from the decades before the protagonist's birth."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    name: str
    era_year: int
    archetype: str  # ruler/artist/outlaw/builder/healer/general/inventor/merchant
    deed: str
    notability: float = Field(ge=0.0, le=1.0)


class HistoricalEvent(BaseModel):
    """A civilizational event the protagonist is born into the aftermath of."""

    model_config = ConfigDict(strict=True, extra="forbid")

    year: int
    kind: str  # war/boom/plague/cultural_movement/disaster/discovery
    title: str
    description: str


class Ancestor(BaseModel):
    """One of the protagonist's forebears, two or three generations back."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    name: str
    generation: int  # 2 = grandparent, 3 = great-grandparent
    traits: TraitVector = Field(default_factory=TraitVector)
    occupation: str
    notable: bool = False
    linked_figure_id: Optional[str] = None


class WorldHistory(BaseModel):
    """The full pre-simulated backdrop for one world."""

    model_config = ConfigDict(strict=True, extra="forbid")

    founding_year: int
    depth_years: int
    figures: list[HistoricalFigure] = Field(default_factory=list)
    events: list[HistoricalEvent] = Field(default_factory=list)
    ancestry: list[Ancestor] = Field(default_factory=list)
    # Max notability across any notable ancestor (0.0 = humble origins).
    lineage_notability: float = Field(default=0.0, ge=0.0, le=1.0)

    def grandparents(self) -> list[Ancestor]:
        return [a for a in self.ancestry if a.generation == 2]


__all__ = ["WorldHistory", "HistoricalFigure", "HistoricalEvent", "Ancestor"]
