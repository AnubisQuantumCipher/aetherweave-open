"""OCEAN Big-Five radar — Braille-canvas pentagon plot.

Five axes, one per Big-Five trait, equally spaced around a centre. Each
input value in ``[0, 1]`` extends its axis from centre toward the rim.
We rasterise the five spokes onto a Braille sub-cell grid so the widget
fits in a small dashboard pane while remaining recognisably angular.

The render function is **pure** — no Textual, no Rich. The widget body
is a thin Static that calls ``self.update(render_ocean_radar(values))``
when its reactive value changes. Tests assert on the string directly.

Axes (canonical OCEAN order, clockwise from north):

    0  Openness            ( -90°)
    1  Conscientiousness   ( -18°)
    2  Extraversion        (  54°)
    3  Agreeableness       ( 126°)
    4  Neuroticism         ( 198°)

Values outside ``[0, 1]`` are clamped — the widget is a viewer, not a
validator; trait scales are the simulator's responsibility.
"""
from __future__ import annotations

import math

from textual.reactive import reactive
from textual.widgets import Static

# Braille canvas geometry.
#
# Each character cell carries a 2-wide × 4-tall dot grid. A canvas of
# ``_COLS`` × ``_ROWS`` cells therefore holds ``_COLS*2`` × ``_ROWS*4``
# addressable dots. The defaults are tuned to render a recognisable
# pentagon while still fitting a 30-col dashboard rail.
_COLS: int = 21
_ROWS: int = 11
_DOT_COLS: int = _COLS * 2
_DOT_ROWS: int = _ROWS * 4

# Bit offset in a Braille cell for each (sub-col, sub-row) sub-dot.
# Canonical Unicode Braille mapping — col 0 carries dots 1/2/3/7, col 1
# carries dots 4/5/6/8.
_BRAILLE_DOT_BITS: dict[tuple[int, int], int] = {
    (0, 0): 0x01, (0, 1): 0x02, (0, 2): 0x04, (0, 3): 0x40,
    (1, 0): 0x08, (1, 1): 0x10, (1, 2): 0x20, (1, 3): 0x80,
}
_BRAILLE_BASE: int = 0x2800

# Five OCEAN axes, clockwise from north. Angles in radians.
_AXIS_ANGLES: tuple[float, ...] = tuple(
    math.radians(-90.0 + 72.0 * i) for i in range(5)
)


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def _plot(canvas: list[list[int]], dx: int, dy: int) -> None:
    """Set the Braille sub-dot at dot-grid ``(dx, dy)`` if in bounds."""
    if dx < 0 or dy < 0 or dx >= _DOT_COLS or dy >= _DOT_ROWS:
        return
    cx, sub_x = divmod(dx, 2)
    cy, sub_y = divmod(dy, 4)
    canvas[cy][cx] |= _BRAILLE_DOT_BITS[(sub_x, sub_y)]


def _line(canvas: list[list[int]], x0: int, y0: int, x1: int, y1: int) -> None:
    """Bresenham line on the dot grid. Inclusive of both endpoints."""
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    x, y = x0, y0
    while True:
        _plot(canvas, x, y)
        if x == x1 and y == y1:
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy


def render_ocean_radar(values: tuple[float, float, float, float, float]) -> str:
    """Render a 5-axis OCEAN radar as a Braille string.

    Args:
        values: ``(openness, conscientiousness, extraversion,
            agreeableness, neuroticism)`` each in ``[0, 1]``. Values
            outside the range are clamped.

    Returns:
        A multi-line string. Every cell is a Braille glyph in the
        range ``U+2800..U+28FF`` so the widget paints uniformly even
        when an axis collapses to the centre.
    """
    if len(values) != 5:
        raise ValueError("OCEAN radar requires exactly 5 values")

    canvas: list[list[int]] = [[0 for _ in range(_COLS)] for _ in range(_ROWS)]

    centre_x = _DOT_COLS // 2
    centre_y = _DOT_ROWS // 2
    radius = min(centre_x, centre_y) - 1

    # Always mark the centre so (0,0,0,0,0) still renders a visible
    # Braille dot rather than collapsing to all-blank.
    _plot(canvas, centre_x, centre_y)

    tips: list[tuple[int, int]] = []
    for value, angle in zip(values, _AXIS_ANGLES):
        v = _clamp01(value)
        tip_x = centre_x + int(round(v * radius * math.cos(angle)))
        tip_y = centre_y + int(round(v * radius * math.sin(angle)))
        tips.append((tip_x, tip_y))
        _line(canvas, centre_x, centre_y, tip_x, tip_y)

    # Outline of the value pentagon — connect each tip to the next.
    for i in range(5):
        x0, y0 = tips[i]
        x1, y1 = tips[(i + 1) % 5]
        _line(canvas, x0, y0, x1, y1)

    lines = [
        "".join(chr(_BRAILLE_BASE | cell) for cell in row)
        for row in canvas
    ]
    return "\n".join(lines)


class OceanRadar(Static):
    """Reactive Big-Five radar. Setting ``values`` redraws the canvas."""

    values: reactive[tuple[float, float, float, float, float]] = reactive(
        (0.5, 0.5, 0.5, 0.5, 0.5)
    )

    def watch_values(
        self, values: tuple[float, float, float, float, float]
    ) -> None:
        self.update(render_ocean_radar(values))
