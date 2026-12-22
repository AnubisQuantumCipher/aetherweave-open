"""Tests for the fame-sparkline widget and its pure render function."""
from __future__ import annotations

from aetherweave.ui.widgets.fame_sparkline import (
    FameSparkline,
    render_fame_sparkline,
)

# Single-line block sparkline glyph family — matches the widget's render.
_BAR_BLOCK = {"▁", "▂", "▃", "▄", "▅", "▆", "▇", "█"}
_PLACEHOLDER = "─"


def test_render_fame_sparkline_empty_history_is_placeholder():
    assert render_fame_sparkline([]) == _PLACEHOLDER
    assert render_fame_sparkline(None) == _PLACEHOLDER


def test_render_fame_sparkline_ten_points_non_empty():
    history = [(2025 + i, i / 9.0) for i in range(10)]
    out = render_fame_sparkline(history)
    assert isinstance(out, str)
    assert len(out) == 10
    # Every glyph is in the block-cell family — no stray characters.
    assert all(ch in _BAR_BLOCK for ch in out)
    # Monotone increasing input -> the last bar is at least as tall as the
    # first. The pure function does not normalise across the y-axis any
    # more aggressively than min/max scaling.
    assert _BARS_HEIGHT[out[-1]] >= _BARS_HEIGHT[out[0]]


def test_render_fame_sparkline_flat_history_is_middle_bar():
    out = render_fame_sparkline([(2025, 0.5), (2026, 0.5), (2027, 0.5)])
    assert len(out) == 3
    # Flat series collapses to a single mid-height ridge.
    assert len(set(out)) == 1


def test_render_fame_sparkline_rejects_malformed_input_gracefully():
    # Non-iterable scalar — fall back to placeholder.
    assert render_fame_sparkline(42) == _PLACEHOLDER

    # Mixed garbage with one good (year, value) tuple — the good one
    # survives, the malformed entries are skipped.
    mixed = [
        (2025, 0.1),
        "not a tuple",
        (2026, "not a number"),
        None,
        (2027, 0.9),
        (1, 2, 3),  # arity mismatch
    ]
    out = render_fame_sparkline(mixed)
    assert isinstance(out, str)
    # Two valid samples survived.
    assert len(out) == 2
    assert all(ch in _BAR_BLOCK for ch in out)


def test_render_fame_sparkline_accepts_bare_floats():
    # The simulator's replay path sometimes drops the year axis.
    out = render_fame_sparkline([0.0, 0.25, 0.5, 0.75, 1.0])
    assert len(out) == 5
    assert all(ch in _BAR_BLOCK for ch in out)


def test_fame_sparkline_widget_empty_and_update_history():
    fs = FameSparkline()
    assert fs.years == []
    assert fs.data == []

    fs.update_history([(2025, 0.12), (2026, 0.34), (2027, 0.56)])
    assert fs.years == [2025, 2026, 2027]
    assert fs.data == [0.12, 0.34, 0.56]

    # A second update fully replaces the prior series.
    fs.update_history([(2030, 0.9)])
    assert fs.years == [2030]
    assert fs.data == [0.9]


def test_fame_sparkline_widget_constructs_with_initial_points():
    fs = FameSparkline([(2020, 0.1), (2021, 0.4)])
    assert fs.years == [2020, 2021]
    assert fs.data == [0.1, 0.4]


# Sparkline glyph -> ordinal height, used by the monotone assertion above.
_BARS_HEIGHT = {ch: i for i, ch in enumerate("▁▂▃▄▅▆▇█")}
