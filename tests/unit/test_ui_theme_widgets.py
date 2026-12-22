"""Tests for the UI theme module and the OCEAN radar / life-sparkline widgets."""
from __future__ import annotations

import pytest

from aetherweave.ui.theme import DEFAULT_THEME, Theme
from aetherweave.ui.widgets import LifeSparkline, OceanRadar, render_ocean_radar


def test_default_theme_palette_has_required_keys():
    required = {"positive", "negative", "neutral", "stress", "tragedy"}
    assert required.issubset(DEFAULT_THEME.palette.keys())
    # Every required colour is a 7-char hex string (# + 6 hex digits) — the
    # palette is the Python mirror of theme.css, not free-form prose.
    for key in required:
        value = DEFAULT_THEME.palette[key]
        assert isinstance(value, str)
        assert value.startswith("#")
        assert len(value) == 7


def test_default_theme_is_a_theme_with_icons_and_rails():
    assert isinstance(DEFAULT_THEME, Theme)
    # Icons and rail widths come pre-populated so widgets can rely on them.
    assert DEFAULT_THEME.icons
    assert DEFAULT_THEME.rail_widths
    assert DEFAULT_THEME.rail_widths["left"] > 0
    assert DEFAULT_THEME.rail_widths["right"] > 0


def _is_braille_only(text: str) -> bool:
    """Every non-newline character lies in the Braille block U+2800..U+28FF."""
    return all(
        ch == "\n" or 0x2800 <= ord(ch) <= 0x28FF
        for ch in text
    )


def _contains_braille(text: str) -> bool:
    return any(0x2800 <= ord(ch) <= 0x28FF for ch in text)


@pytest.mark.parametrize(
    "values",
    [
        (0.0, 0.0, 0.0, 0.0, 0.0),
        (0.5, 0.5, 0.5, 0.5, 0.5),
        (1.0, 1.0, 1.0, 1.0, 1.0),
        (0.1, 0.9, 0.3, 0.7, 0.5),  # skewed values still render
    ],
)
def test_render_ocean_radar_returns_non_empty_braille(values):
    out = render_ocean_radar(values)
    assert isinstance(out, str)
    assert out
    assert _contains_braille(out)
    # Multi-line canvas — at least 2 rows.
    assert out.count("\n") >= 1
    # Every rendered char is in the Braille block (or a newline).
    assert _is_braille_only(out)


def test_render_ocean_radar_clamps_out_of_range_values():
    # Should not raise and should still produce Braille.
    out = render_ocean_radar((-1.0, 2.0, 0.5, -0.5, 1.5))
    assert _contains_braille(out)


def test_render_ocean_radar_wrong_arity_raises():
    with pytest.raises(ValueError):
        render_ocean_radar((0.5, 0.5, 0.5))  # type: ignore[arg-type]


def test_ocean_radar_widget_constructs():
    # Just instantiate — full mount needs a Textual App context, which the
    # screens-tests already cover. The constructor wiring is what we're
    # guarding against here.
    widget = OceanRadar()
    assert widget.values == (0.5, 0.5, 0.5, 0.5, 0.5)


def test_life_sparkline_split_empty_and_update_history():
    sl = LifeSparkline()
    assert sl.years == []
    assert sl.data == []

    sl.update_history([(2025, 72.0), (2026, 70.5), (2027, 68.1)])
    assert sl.years == [2025, 2026, 2027]
    assert sl.data == [72.0, 70.5, 68.1]

    # Re-replacing the history wholly substitutes the prior series.
    sl.update_history([(2030, 50.0)])
    assert sl.years == [2030]
    assert sl.data == [50.0]


def test_life_sparkline_constructs_with_initial_points():
    sl = LifeSparkline([(2020, 10.0), (2021, 11.5)])
    assert sl.years == [2020, 2021]
    assert sl.data == [10.0, 11.5]
