"""FameSparkline — fame_score history as a Sparkline.

Mirrors :class:`LifeSparkline`. The simulator feeds ``(year, fame_score)``
tuples each tick; this widget forwards the values into Textual's stock
Sparkline, retaining ``self.years`` so dashboard panes can correlate the
most recent sample with the simulation clock.

The pure :func:`render_fame_sparkline` returns an ASCII bar-sparkline so
unit tests can assert shape without spinning up a Textual app context.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from textual.widgets import Sparkline

# Eight Unicode "block lower" cells. The ASCII fallback uses these because
# Textual's Sparkline already paints in this glyph family — the pure
# render function should look familiar next to the widget output.
_BARS: tuple[str, ...] = (
    "▁", "▂", "▃", "▄",
    "▅", "▆", "▇", "█",
)
_PLACEHOLDER: str = "─"  # horizontal box-drawing dash for empty history


def render_fame_sparkline(history: Any) -> str:
    """Render fame-score history as a single-line block sparkline.

    Args:
        history: An iterable of ``(year, value)`` tuples. ``None`` and
            non-iterables are treated as empty. Individual entries that
            are not 2-element ``(year, value)`` tuples — or whose value
            does not coerce to ``float`` — are silently skipped so a
            transient bad sample never crashes the dashboard.

    Returns:
        A single-line string of block glyphs, one per accepted sample.
        Returns the placeholder dash when no samples survive parsing.
    """
    values = _coerce_values(history)
    if not values:
        return _PLACEHOLDER

    lo = min(values)
    hi = max(values)
    span = hi - lo
    # Flat series — every sample maps to the middle bar so the eye sees
    # a steady ridge rather than an all-min trough.
    if span <= 0.0:
        return _BARS[len(_BARS) // 2] * len(values)

    last = len(_BARS) - 1
    out = []
    for v in values:
        idx = int(round((v - lo) / span * last))
        if idx < 0:
            idx = 0
        elif idx > last:
            idx = last
        out.append(_BARS[idx])
    return "".join(out)


def _coerce_values(history: Any) -> list[float]:
    if history is None:
        return []
    try:
        iterator = iter(history)
    except TypeError:
        return []
    values: list[float] = []
    for entry in iterator:
        # Accept (year, value) tuples; tolerate bare floats too because
        # the simulator's older intermediate streams sometimes drop the
        # year axis after replay.
        try:
            if isinstance(entry, (int, float)):
                values.append(float(entry))
                continue
            _, value = entry
            values.append(float(value))
        except (TypeError, ValueError):
            continue
    return values


class FameSparkline(Sparkline):
    """Sparkline that accepts ``(year, fame_score)`` tuples."""

    def __init__(
        self,
        points: Iterable[tuple[int, float]] | None = None,
        *,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        years, values = self._split(points)
        super().__init__(values, name=name, id=id, classes=classes)
        self.years: list[int] = years

    def update_history(self, points: Iterable[tuple[int, float]]) -> None:
        """Replace the sparkline data with a fresh ``(year, value)`` series."""
        years, values = self._split(points)
        self.years = years
        self.data = values

    @staticmethod
    def _split(
        points: Iterable[tuple[int, float]] | None,
    ) -> tuple[list[int], list[float]]:
        if points is None:
            return [], []
        years: list[int] = []
        values: list[float] = []
        for year, value in points:
            years.append(int(year))
            values.append(float(value))
        return years, values
