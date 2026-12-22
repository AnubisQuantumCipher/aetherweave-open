"""TraitVector and related personality/identity models."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TraitVector(BaseModel):
    """Big Five + custom dimensions (standardized ~ -2..+2 or 0..1 range as convenient).

    Drift from experience is slow and realistic. Heritability for offspring.
    No simplistic "good/bad" — every pole has upsides and costs.
    """

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    openness: float = Field(default=0.0, ge=-2.0, le=2.0)
    conscientiousness: float = Field(default=0.0, ge=-2.0, le=2.0)
    extraversion: float = Field(default=0.0, ge=-2.0, le=2.0)
    agreeableness: float = Field(default=0.0, ge=-2.0, le=2.0)
    neuroticism: float = Field(default=0.0, ge=-2.0, le=2.0)

    # Custom / project-specific
    ambition: float = Field(default=0.0, ge=-2.0, le=2.0)
    # Legacy axis, correlated with high-Openness / low-Neuroticism; kept writable for existing callers.
    risk_tolerance: float = Field(default=0.0, ge=-2.0, le=2.0)
    traditionalism: float = Field(default=0.0, ge=-2.0, le=2.0)
    curiosity: float = Field(default=0.0, ge=-2.0, le=2.0)

    def drift_from_experience(self, events: list[dict[str, Any]], intensity: float = 1.0) -> TraitVector:
        """Very slow, realistic drift. Called by Psychology/Director after significant periods."""
        # Placeholder implementation (Phase 1): tiny nudges based on event valence/tags.
        # Real version will be more sophisticated (stage-aware, diminishing returns).
        d = self.model_copy(deep=True)
        for ev in events:
            val = float(ev.get("valence", 0.0)) * intensity * 0.015
            tags = ev.get("tags", [])
            if "achievement" in tags or "career" in tags:
                d.conscientiousness = max(-2.0, min(2.0, d.conscientiousness + val * 0.6))
                d.ambition = max(-2.0, min(2.0, d.ambition + val * 0.4))
            if "social" in tags or "family" in tags:
                d.agreeableness = max(-2.0, min(2.0, d.agreeableness + val * 0.5))
                d.extraversion = max(-2.0, min(2.0, d.extraversion + val * 0.3))
            if "trauma" in tags or "loss" in tags:
                d.neuroticism = max(-2.0, min(2.0, d.neuroticism + abs(val) * 0.8))
        return d

    def heritability_blend(self, other: TraitVector, mutation: float = 0.12) -> TraitVector:
        """Blend for offspring (genetics + environment). Mutation adds small noise."""
        import random

        rng = random.Random()  # caller should pass seeded RNG in real use
        blended: dict[str, float] = {}
        for field_name in type(self).model_fields:
            a = getattr(self, field_name)
            b = getattr(other, field_name)
            mid = (a + b) / 2.0
            noise = (rng.random() - 0.5) * 2 * mutation
            blended[field_name] = max(-2.0, min(2.0, mid + noise))
        return TraitVector(**blended)

    def to_vector(self) -> list[float]:
        return [getattr(self, f) for f in type(self).model_fields]

    def to_ocean_unit(self) -> tuple[float, float, float, float, float]:
        """Big Five projected to [0, 1] via (v + 1.0) / 2.0, clamped.

        Returns (O, C, E, A, N). The internal scale is wider than [-1, +1]
        (defaults to [-2, +2]); values outside [-1, +1] are clamped to the
        unit interval, which is what downstream OCEAN consumers expect.
        """
        def norm(v: float) -> float:
            u = (v + 1.0) / 2.0
            if u < 0.0:
                return 0.0
            if u > 1.0:
                return 1.0
            return u
        return (
            norm(self.openness),
            norm(self.conscientiousness),
            norm(self.extraversion),
            norm(self.agreeableness),
            norm(self.neuroticism),
        )