"""TUI screens (dashboard, decision, inspect, postmortem, etc.)."""
from __future__ import annotations

from .decision import DecisionScreen, derive_options
from .godview import (
    SORT_KEYS,
    GodViewScreen,
    build_rows,
    derive_era,
    group_by_lineage,
    sort_rows,
)
from .postmortem import (
    PostmortemScreen,
    derive_accolades,
    render_postmortem_text,
    top_relationships,
    top_relationships_by_salience,
    vital_sparkline,
)

__all__ = [
    "DecisionScreen",
    "derive_options",
    "PostmortemScreen",
    "derive_accolades",
    "render_postmortem_text",
    "top_relationships",
    "top_relationships_by_salience",
    "vital_sparkline",
    "GodViewScreen",
    "build_rows",
    "sort_rows",
    "derive_era",
    "group_by_lineage",
    "SORT_KEYS",
]
