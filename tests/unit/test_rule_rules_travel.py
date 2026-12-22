"""Tests for the location-opportunity rule module."""
from __future__ import annotations

from aetherweave.simulation.rules.rules_travel import (
    opportunity_delta,
    relocation_cost_factor,
)


def test_opportunity_delta_positive_when_target_higher():
    assert opportunity_delta(0.4, 0.7) > 0.0


def test_opportunity_delta_negative_when_target_lower():
    assert opportunity_delta(0.8, 0.3) < 0.0


def test_opportunity_delta_zero_when_equal():
    assert opportunity_delta(0.5, 0.5) == 0.0


def test_relocation_cost_factor_higher_when_married():
    single = relocation_cost_factor(0.5, married=False)
    married = relocation_cost_factor(0.5, married=True)
    assert married > single


def test_high_openness_reduces_cost():
    low = relocation_cost_factor(0.1, married=False)
    high = relocation_cost_factor(0.9, married=False)
    assert high < low


def test_relocation_cost_factor_floored():
    # extreme openness must not push cost below the 0.25 floor
    c = relocation_cost_factor(10.0, married=False)
    assert c >= 0.25


def test_relocation_cost_factor_capped():
    # negative openness must not push cost above the 2.0 cap
    c = relocation_cost_factor(-10.0, married=True)
    assert c <= 2.0
