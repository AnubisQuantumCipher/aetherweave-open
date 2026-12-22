"""Tests for the exponential skill-learning rule + promotion probability."""
from __future__ import annotations

from aetherweave.simulation.rules.skills import (
    skill_to_promotion_probability,
    tick_skill_exponential,
)


def test_tick_from_zero_grows():
    s = tick_skill_exponential(0.0)
    assert s > 0.0
    assert s < 10.0


def test_tick_at_ceiling_saturates():
    s = tick_skill_exponential(10.0)
    assert s == 10.0


def test_tick_above_ceiling_clamped():
    s = tick_skill_exponential(11.5)
    assert s == 10.0


def test_repeated_ticks_asymptote_within_one_percent_of_ceiling():
    skill = 0.0
    for _ in range(200):
        skill = tick_skill_exponential(skill)
    assert skill <= 10.0
    assert (10.0 - skill) / 10.0 < 0.01


def test_higher_practice_intensity_faster():
    low = tick_skill_exponential(2.0, practice_intensity=0.5)
    high = tick_skill_exponential(2.0, practice_intensity=2.0)
    assert high > low


def test_higher_learning_rate_faster():
    slow = tick_skill_exponential(2.0, learning_rate=0.04)
    fast = tick_skill_exponential(2.0, learning_rate=0.16)
    assert fast > slow


def test_tick_monotonic_in_current_skill():
    a = tick_skill_exponential(3.0)
    b = tick_skill_exponential(5.0)
    assert b > a


def test_promotion_monotonic_in_skill():
    a = skill_to_promotion_probability(2.0, tenure_years=3.0, education_years=12.0)
    b = skill_to_promotion_probability(8.0, tenure_years=3.0, education_years=12.0)
    assert b > a


def test_promotion_monotonic_in_tenure():
    a = skill_to_promotion_probability(5.0, tenure_years=1.0, education_years=12.0)
    b = skill_to_promotion_probability(5.0, tenure_years=10.0, education_years=12.0)
    assert b > a


def test_promotion_monotonic_in_education():
    a = skill_to_promotion_probability(5.0, tenure_years=3.0, education_years=8.0)
    b = skill_to_promotion_probability(5.0, tenure_years=3.0, education_years=20.0)
    assert b > a


def test_promotion_clamped_lower():
    p = skill_to_promotion_probability(
        0.0, tenure_years=0.0, education_years=0.0, base_p=-5.0
    )
    assert p == 0.0


def test_promotion_clamped_upper():
    p = skill_to_promotion_probability(
        10.0, tenure_years=50.0, education_years=30.0
    )
    assert p == 0.3


def test_promotion_within_bounds_for_realistic_inputs():
    p = skill_to_promotion_probability(6.0, tenure_years=4.0, education_years=14.0)
    assert 0.0 <= p <= 0.3
