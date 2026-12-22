"""Domain-specific authored-action pattern catalogs.

Each submodule exports a ``PATTERNS`` tuple of (regex, builder) pairs the
main action classifier walks first-match-wins. Domains are split out so
the catalog can grow wide without one giant file.
"""
from __future__ import annotations

from aetherweave.simulation.classifier_patterns import (
    career_path,
    civic_politics,
    cult_religious,
    dark_crime,
    identity_body,
    lifestyle_extreme,
    mafia_organised,
    mental_chronic_health,
    paranormal_mythic,
    relationships_adult,
)

__all__ = [
    "career_path",
    "civic_politics",
    "cult_religious",
    "dark_crime",
    "identity_body",
    "lifestyle_extreme",
    "mafia_organised",
    "mental_chronic_health",
    "paranormal_mythic",
    "relationships_adult",
]
