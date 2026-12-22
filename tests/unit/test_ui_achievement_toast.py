"""Tests for the AchievementToast widget + ``render_achievement`` pure fn."""
from __future__ import annotations

from aetherweave.ui.widgets.achievement_toast import (
    AchievementToast,
    render_achievement,
)


def test_render_contains_title():
    out = render_achievement("First Steps")
    assert "First Steps" in out


def test_render_is_multi_line():
    out = render_achievement("First Steps")
    # Box drawing requires top + content + bottom — at least 3 lines.
    assert out.count("\n") >= 2


def test_render_contains_subtitle_when_set():
    out = render_achievement("First Steps", "Took your first walk")
    assert "Took your first walk" in out
    # Subtitle adds a content row, so the box is now 4 lines tall.
    assert out.count("\n") >= 3


def test_render_omits_subtitle_row_when_empty():
    out_plain = render_achievement("Solo")
    out_blank = render_achievement("Solo", "")
    assert out_plain == out_blank


def test_render_box_is_rectangular():
    out = render_achievement("Hello", "World!")
    rows = out.split("\n")
    widths = {len(row) for row in rows}
    assert len(widths) == 1


def test_render_box_uses_ascii_frame_chars():
    out = render_achievement("Pinned")
    rows = out.split("\n")
    assert rows[0].startswith("+") and rows[0].endswith("+")
    assert rows[-1].startswith("+") and rows[-1].endswith("+")
    # Interior rows start and end with the vertical glyph.
    for row in rows[1:-1]:
        assert row.startswith("|") and row.endswith("|")


def test_achievement_toast_widget_constructs():
    widget = AchievementToast()
    # show() must be callable without raising; the actual DOM update is
    # exercised by the Textual app tests.
    assert hasattr(widget, "show")
    assert callable(widget.show)
