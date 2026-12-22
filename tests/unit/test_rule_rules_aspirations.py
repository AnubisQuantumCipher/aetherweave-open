"""Tests for pure aspiration-progress math."""
from __future__ import annotations

from aetherweave.simulation.rules.rules_aspirations import (
    achievement_threshold,
    progress_step,
)


def test_progress_monotonic_non_decreasing() -> None:
    p = 0.0
    for events in [0, 1, 2, 0, 3, 5]:
        nxt = progress_step(p, events, required=20)
        assert nxt >= p
        p = nxt


def test_achievement_threshold_true_at_one() -> None:
    assert achievement_threshold(1.0) is True


def test_achievement_threshold_false_below_one() -> None:
    assert achievement_threshold(0.999) is False
    assert achievement_threshold(0.0) is False


def test_progress_clamped_lower_bound() -> None:
    p = progress_step(0.0, 0, required=10)
    assert p == 0.0


def test_progress_clamped_upper_bound() -> None:
    # Overshoot the required count; clamp must hold at 1.0.
    p = progress_step(0.5, 999, required=4)
    assert p == 1.0


def test_progress_clamped_upper_from_saturated_start() -> None:
    p = progress_step(1.0, 5, required=10)
    assert p == 1.0


def test_progress_negative_event_count_treated_as_zero() -> None:
    p = progress_step(0.4, -3, required=10)
    assert p == 0.4


def test_required_zero_short_circuits_to_one() -> None:
    p = progress_step(0.0, 0, required=0)
    assert p == 1.0
    assert achievement_threshold(p) is True


def test_partial_progress_accumulates() -> None:
    p = progress_step(0.0, 2, required=10)
    assert p == 0.2
    p = progress_step(p, 3, required=10)
    assert p == 0.5
    assert achievement_threshold(p) is False


def test_progress_within_unit_interval() -> None:
    # Sweep a range of inputs; every result must stay in [0, 1].
    for cur in [0.0, 0.25, 0.5, 0.75, 1.0]:
        for events in [0, 1, 5, 100]:
            for req in [1, 4, 25, 100]:
                p = progress_step(cur, events, required=req)
                assert 0.0 <= p <= 1.0
