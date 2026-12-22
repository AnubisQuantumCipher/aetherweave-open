"""AchievementToast — brief ribbon-earned notification banner.

A pure render function builds a multi-line ASCII box around the title
(and an optional subtitle). The widget body is a thin Static subclass
that calls ``self.update(render_achievement(...))`` via ``show(...)``.

The box is sized to the longest visible line so titles of arbitrary
length still produce a tight, centred banner. Tests assert on the pure
string — no Textual mount required.
"""
from __future__ import annotations

from textual.widgets import Static


_HORIZONTAL: str = "-"
_VERTICAL: str = "|"
_CORNER: str = "+"
# Inner horizontal padding around the centred text.
_PADDING: int = 2


def _frame(width: int) -> str:
    return _CORNER + (_HORIZONTAL * width) + _CORNER


def _row(text: str, width: int) -> str:
    return _VERTICAL + text.center(width) + _VERTICAL


def render_achievement(title: str, subtitle: str = "") -> str:
    """Render an achievement toast as a multi-line ASCII box.

    Args:
        title: Headline text — always rendered, even when empty.
        subtitle: Secondary line. When non-empty, included as a third
            row beneath the title; when empty, the toast is two lines
            tall.

    Returns:
        A multi-line string with a ``+--+`` border, a centred title,
        and (when present) a centred subtitle.
    """
    lines = [title]
    if subtitle:
        lines.append(subtitle)
    inner = max(len(line) for line in lines) + _PADDING * 2

    rows = [_frame(inner)]
    rows.extend(_row(line, inner) for line in lines)
    rows.append(_frame(inner))
    return "\n".join(rows)


class AchievementToast(Static):
    """Static banner that re-renders when ``show(title, subtitle)`` fires."""

    def show(self, title: str, subtitle: str = "") -> None:
        """Update the toast body with a fresh title and subtitle."""
        self.update(render_achievement(title, subtitle))
