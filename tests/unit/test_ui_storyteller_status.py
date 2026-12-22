"""Tests for the StorytellerStatus footer widget + pure render."""
from __future__ import annotations

import pytest

from aetherweave.ui.widgets.storyteller_status import (
    StorytellerStatus,
    render_storyteller,
)


def test_render_contains_storyteller_name():
    out = render_storyteller("Cassandra", {"value": 0.42})
    assert "Cassandra" in out
    assert out.startswith("Director:")


def test_render_reflects_positive_tension_sign():
    out = render_storyteller("Cassandra", {"value": 0.42})
    assert "+0.42" in out
    assert "-" not in out.split("tension")[1]


def test_render_reflects_negative_tension_sign():
    out = render_storyteller("Loki", {"value": -0.30})
    assert "-0.30" in out


def test_render_reflects_zero_tension_with_signed_zero():
    out = render_storyteller("Quiet", {"value": 0.0})
    # ":+.2f" prints zero as +0.00 — the sign-bit reads at a glance.
    assert "+0.00" in out


def test_render_handles_missing_value_key():
    out = render_storyteller("Cassandra", {})
    assert "Cassandra" in out
    assert "+0.00" in out


def test_render_handles_non_numeric_value():
    out = render_storyteller("Cassandra", {"value": "loud"})
    assert "+0.00" in out


def test_render_handles_empty_name():
    out = render_storyteller("", {"value": 0.1})
    assert "(none)" in out


def test_render_handles_whitespace_name():
    out = render_storyteller("   ", {"value": 0.1})
    assert "(none)" in out


def test_render_line_shape_has_separator():
    out = render_storyteller("Cassandra", {"value": 0.42})
    assert " | " in out
    assert out.count("\n") == 0


@pytest.mark.parametrize(
    "value,expected_fragment",
    [
        (0.0, "+0.00"),
        (0.5, "+0.50"),
        (-0.5, "-0.50"),
        (1.234, "+1.23"),
        (-1.236, "-1.24"),
    ],
)
def test_render_signed_two_decimals(value, expected_fragment):
    out = render_storyteller("Cassandra", {"value": value})
    assert expected_fragment in out


def test_storyteller_status_widget_constructs():
    widget = StorytellerStatus()
    assert isinstance(widget, StorytellerStatus)


def test_storyteller_status_update_state_calls_pure_render(monkeypatch):
    widget = StorytellerStatus()
    captured: list[str] = []
    monkeypatch.setattr(widget, "update", lambda content: captured.append(content))
    widget.update_state("Cassandra", {"value": 0.42})
    assert len(captured) == 1
    assert captured[0] == render_storyteller("Cassandra", {"value": 0.42})
