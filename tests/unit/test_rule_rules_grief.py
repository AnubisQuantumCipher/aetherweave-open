"""Tests for the bereavement-decay rule module."""
from __future__ import annotations

import pytest

from aetherweave.simulation.rules.rules_grief import (
    compounding_grief_factor,
    grief_intensity_at,
)


def test_intensity_at_zero_equals_peak():
    assert grief_intensity_at(0) == 0.6


def test_intensity_at_zero_custom_peak():
    assert grief_intensity_at(0, peak=0.9) == 0.9


def test_intensity_decays_with_time():
    a = grief_intensity_at(0)
    b = grief_intensity_at(1)
    c = grief_intensity_at(5)
    d = grief_intensity_at(20)
    assert a > b > c > d


def test_intensity_strictly_positive_for_finite_years():
    assert grief_intensity_at(50) > 0.0


def test_intensity_negative_years_clamped_to_peak():
    assert grief_intensity_at(-3) == pytest.approx(0.6)


def test_intensity_zero_peak_stays_zero():
    assert grief_intensity_at(10, peak=0.0) == 0.0


def test_compounding_single_grief_is_one():
    assert compounding_grief_factor(0) == 1.0
    assert compounding_grief_factor(1) == 1.0


def test_compounding_greater_than_one_for_multiple_griefs():
    assert compounding_grief_factor(2) > 1.0
    assert compounding_grief_factor(3) > 1.0
    assert compounding_grief_factor(5) > 1.0


def test_compounding_monotonic_in_grief_count():
    a = compounding_grief_factor(2)
    b = compounding_grief_factor(3)
    c = compounding_grief_factor(4)
    d = compounding_grief_factor(7)
    assert a < b < c < d


def test_compounding_super_linear_in_tail():
    # super-linear tail: factor(4) - factor(3) should exceed factor(3) - factor(2)
    delta_low = compounding_grief_factor(3) - compounding_grief_factor(2)
    delta_high = compounding_grief_factor(7) - compounding_grief_factor(6)
    assert delta_high > delta_low
