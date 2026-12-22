"""Central UI theme: palette, icons, rail widths.

The CSS file (`theme.css`) owns Textual widget styling. This module is the
Python-side mirror so widgets and screens that need a colour at render
time (e.g. Rich markup, glyphs, sparkline tints) can look it up by
semantic name rather than re-typing a hex literal.

Single source-of-truth shape:

* ``Theme.palette`` — semantic colour keys → hex strings. Keys are
  intentionally narrow (positive/negative/neutral/stress/tragedy); add
  new ones only when a widget needs a colour CSS can't deliver.
* ``Theme.icons`` — single-glyph short names used in headers, status
  rails, and event lines.
* ``Theme.rail_widths`` — fixed column widths for the dashboard rails
  (left portrait/essence, right context). The centre stretches.

`DEFAULT_THEME` is the live instance widgets import; swapping it out is
a future affordance (high-contrast, sepia, etc.).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Theme:
    """Named palette + glyphs + layout constants shared across the TUI."""

    palette: dict[str, str] = field(default_factory=dict)
    icons: dict[str, str] = field(default_factory=dict)
    rail_widths: dict[str, int] = field(default_factory=dict)


DEFAULT_THEME: Theme = Theme(
    palette={
        # Aligned with theme.css. Keys are semantic, not visual.
        "positive": "#5fb89f",   # teal — gains, growth, recovery
        "negative": "#c25b5b",   # crimson — loss, illness, conflict
        "neutral":  "#c5a26f",   # gold — accent / steady state
        "stress":   "#d9a45a",   # amber — pressure, opportunity-with-cost
        "tragedy":  "#a89cd9",   # lavender — psych break, death, grief
        # Surfaces (mirror theme.css so Python-side overlays stay aligned).
        "bg":       "#0f0c1a",
        "fg":       "#e8e1d0",
        "surface":  "#2d2553",
    },
    icons={
        "heart":     "♥",
        "skull":     "☠",
        "spark":     "✦",
        "thread":    "𓋘",
        "weave":     "🜁",
        "eye":       "◉",
        "scroll":    "❧",
        "warning":   "⚠",
    },
    rail_widths={
        "left":   30,
        "right":  30,
        # Centre fills remainder; recorded only so callers can size relative panes.
        "centre_min": 40,
    },
)
