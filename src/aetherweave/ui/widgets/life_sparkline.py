"""LifeSparkline — thin wrapper around ``textual.widgets.Sparkline``.

The simulator yields a stream of ``(year, value)`` samples per metric
(vitality, stress, mental, etc.). Textual's stock Sparkline takes a flat
``Sequence[float]``; this wrapper accepts the ``(year, value)`` tuple
shape the dashboard already produces and forwards the values, dropping
the year axis (a sparkline has no x-labels by design).

Years are retained as ``self.years`` so callers can correlate the most
recent sample with the simulation clock without re-zipping.
"""
from __future__ import annotations

from collections.abc import Iterable

from textual.widgets import Sparkline


class LifeSparkline(Sparkline):
    """Sparkline that accepts ``(year, value)`` tuples."""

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
