"""Tests for hobby engagement drift + stress relief math."""
from __future__ import annotations

from aetherweave.simulation.rules.rules_hobbies import (
    engagement_drift,
    stress_relief_for_hobby,
)


def test_engagement_drift_decreases_with_high_neuroticism():
    low = engagement_drift(0.7, neuroticism=0.1, years_practiced=2)
    high = engagement_drift(0.7, neuroticism=0.9, years_practiced=2)
    assert high < low


def test_engagement_drift_tenure_dampens_decay():
    # Same neuroticism, more years practiced -> habit buffer slows decay
    short = engagement_drift(0.7, neuroticism=0.8, years_practiced=0)
    long = engagement_drift(0.7, neuroticism=0.8, years_practiced=25)
    assert long > short


def test_engagement_drift_clamped_lower():
    # Already-zero engagement with hostile inputs cannot go negative
    e = engagement_drift(0.0, neuroticism=1.0, years_practiced=0)
    assert e == 0.0
    assert e >= 0.0


def test_engagement_drift_clamped_upper():
    # Already-full engagement with friendly inputs cannot exceed 1.0
    e = engagement_drift(1.0, neuroticism=0.0, years_practiced=50)
    assert e == 1.0
    assert e <= 1.0


def test_engagement_drift_stays_within_bounds_for_realistic_inputs():
    e = engagement_drift(0.5, neuroticism=0.4, years_practiced=6)
    assert 0.0 <= e <= 1.0


def test_stress_relief_scales_with_engagement():
    low = stress_relief_for_hobby(0.1, base_relief=10.0)
    mid = stress_relief_for_hobby(0.5, base_relief=10.0)
    high = stress_relief_for_hobby(0.9, base_relief=10.0)
    assert low < mid < high


def test_stress_relief_zero_engagement_yields_zero():
    r = stress_relief_for_hobby(0.0, base_relief=15.0)
    assert r == 0.0


def test_stress_relief_full_engagement_yields_base():
    r = stress_relief_for_hobby(1.0, base_relief=15.0)
    assert r == 15.0


def test_stress_relief_clamps_engagement_above_one():
    r = stress_relief_for_hobby(1.5, base_relief=10.0)
    assert r == 10.0


def test_stress_relief_clamps_engagement_below_zero():
    r = stress_relief_for_hobby(-0.4, base_relief=10.0)
    assert r == 0.0
