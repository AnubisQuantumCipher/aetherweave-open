"""Tests for the religion rules: devotion -> resilience + observance."""
from __future__ import annotations

from aetherweave.simulation.rules.rules_religion import (
    observance_probability,
    resilience_bonus,
)


def test_resilience_bonus_zero_at_zero_devotion():
    assert resilience_bonus(0.0) == 0.0


def test_resilience_bonus_monotonic_in_devotion():
    values = [resilience_bonus(d) for d in (0.0, 0.1, 0.25, 0.5, 0.75, 1.0)]
    for a, b in zip(values, values[1:]):
        assert b >= a
    # Strict over the whole sweep
    assert values[-1] > values[0]


def test_resilience_bonus_clamped_above_one():
    # Out-of-range inputs are clamped, never blow up.
    assert resilience_bonus(2.5) == resilience_bonus(1.0)


def test_resilience_bonus_clamped_below_zero():
    assert resilience_bonus(-3.0) == 0.0


def test_observance_probability_monotonic_in_devotion():
    values = [observance_probability(d) for d in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)]
    for a, b in zip(values, values[1:]):
        assert b > a


def test_observance_probability_has_floor():
    # Even at zero devotion there's a small floor.
    assert observance_probability(0.0) >= 0.02


def test_observance_probability_clamped_upper():
    # Out-of-range high inputs cap at 0.95.
    assert observance_probability(5.0) <= 0.95


def test_observance_probability_within_unit_interval():
    for d in (0.0, 0.3, 0.7, 1.0):
        p = observance_probability(d)
        assert 0.0 <= p <= 1.0
