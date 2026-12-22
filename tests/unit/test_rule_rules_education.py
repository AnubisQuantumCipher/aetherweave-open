"""Tests for the pure education-progression rules."""
from __future__ import annotations

import pytest

from aetherweave.simulation.rules.rules_education import (
    admission_probability,
    degree_income_multiplier,
    school_stage_for_age,
)


def test_school_stage_primary_for_age_8():
    assert school_stage_for_age(8) == "primary"


def test_school_stage_preschool_for_toddler():
    assert school_stage_for_age(3) == "preschool"


def test_school_stage_secondary_for_teen():
    assert school_stage_for_age(15) == "secondary"


def test_school_stage_tertiary_for_undergrad_age():
    assert school_stage_for_age(20) == "tertiary"


def test_school_stage_postgrad_for_adult():
    assert school_stage_for_age(30) == "postgrad"


def test_school_stage_boundary_5_is_primary():
    assert school_stage_for_age(5) == "primary"


def test_school_stage_boundary_11_is_secondary():
    assert school_stage_for_age(11) == "secondary"


def test_degree_income_multiplier_phd_above_one():
    assert degree_income_multiplier("phd") > 1.0


def test_degree_income_multiplier_monotone_ladder():
    none = degree_income_multiplier("none")
    hs = degree_income_multiplier("high_school")
    bach = degree_income_multiplier("bachelor")
    masters = degree_income_multiplier("master")
    phd = degree_income_multiplier("phd")
    assert none < hs < bach < masters < phd


def test_degree_income_multiplier_case_insensitive():
    assert degree_income_multiplier("PhD") == degree_income_multiplier("phd")


def test_degree_income_multiplier_unknown_label_defaults_to_one():
    assert degree_income_multiplier("nonexistent_degree_xyz") == 1.0


def test_admission_probability_monotonic_in_conscientiousness():
    low = admission_probability(0.2, openness=0.5)
    mid = admission_probability(0.5, openness=0.5)
    high = admission_probability(0.9, openness=0.5)
    assert low < mid < high


def test_admission_probability_monotonic_in_openness():
    low = admission_probability(0.5, openness=0.1)
    high = admission_probability(0.5, openness=0.9)
    assert high > low


def test_admission_probability_clamped_lower():
    p = admission_probability(0.0, openness=0.0, base=-5.0)
    assert p == 0.0


def test_admission_probability_clamped_upper():
    p = admission_probability(1.0, openness=1.0, base=5.0)
    assert p == 1.0


def test_admission_probability_base_at_neutral_traits():
    p = admission_probability(0.5, openness=0.5, base=0.42)
    assert p == pytest.approx(0.42)
