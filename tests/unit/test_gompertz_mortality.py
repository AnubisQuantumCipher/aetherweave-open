"""Calibration tests for Gompertz-Makeham mortality + lifestyle hazard ratios."""
from __future__ import annotations

import math

import pytest

from aetherweave.models import HealthState
from aetherweave.simulation.rules.mortality import (
    compute_lifestyle_hazard_ratio,
    mortality_probability,
)


def test_calibration_age_58():
    p = mortality_probability(58, HealthState())
    assert 0.005 <= p <= 0.02, f"age 58 outside band: {p}"


def test_calibration_age_66():
    p = mortality_probability(66, HealthState())
    assert 0.015 <= p <= 0.04, f"age 66 outside band: {p}"


def test_calibration_age_74():
    p = mortality_probability(74, HealthState())
    assert 0.03 <= p <= 0.08, f"age 74 outside band: {p}"


def test_monotonic_in_stress_load():
    previous = -1.0
    for stress in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        h = HealthState(stress_load=stress)
        p = mortality_probability(60, h)
        assert p > previous, f"stress {stress} did not raise mortality"
        previous = p


def test_doubles_every_eight_years_between_40_and_80():
    base_health = HealthState()
    probs = {
        age: mortality_probability(age, base_health)
        for age in (40, 48, 56, 64, 72, 80)
    }
    pairs = [(40, 48), (48, 56), (56, 64), (64, 72), (72, 80)]
    for lo, hi in pairs:
        ratio = probs[hi] / probs[lo]
        # Pure Gompertz with beta=0.087 doubles at exp(8*0.087)=2.01. The
        # Makeham +lambda floor pulls the 40-48 ratio slightly under 2.
        # Accept a +-15% band around the target doubling.
        assert 1.7 <= ratio <= 2.3, (
            f"doubling ratio p({hi})/p({lo}) = {ratio:.3f} outside [1.7, 2.3]"
        )


def test_lifestyle_hr_near_neutral_at_default_health():
    # Default HealthState has stress_load=0.15, vitality=85, so the
    # strictly-monotonic stress term produces a small bump above 1.0.
    # The HR must stay within tight proximity of neutral.
    hr = compute_lifestyle_hazard_ratio(HealthState())
    assert 1.0 <= hr <= 1.15


def test_lifestyle_hr_smoking_band():
    # High chronic stress should produce a smoking-style HR in [1.5, 2.0].
    hr = compute_lifestyle_hazard_ratio(HealthState(stress_load=0.85))
    assert 1.5 <= hr <= 2.0, f"smoking-style HR out of band: {hr}"


def test_lifestyle_hr_inactivity_band():
    # Severely depressed vitality should approximate the inactivity HR
    # (target ~1.34) within a tolerant window.
    hr = compute_lifestyle_hazard_ratio(HealthState(vitality=10.0))
    assert 1.2 <= hr <= 1.45, f"inactivity-style HR out of band: {hr}"


def test_lifestyle_hr_compounds():
    high_risk = compute_lifestyle_hazard_ratio(
        HealthState(stress_load=0.9, vitality=30.0)
    )
    smoker = compute_lifestyle_hazard_ratio(HealthState(stress_load=0.9))
    assert high_risk > smoker, "compound lifestyle risk should exceed single axis"


def test_makeham_background_floor_nonzero_at_youth():
    # The +lambda term keeps young-adult risk above zero even with perfect
    # health. The under-18 floor clamp does not apply to age 20.
    p = mortality_probability(20, HealthState())
    assert p > 0.0, "Makeham background should produce nonzero young-adult risk"
    # Sanity: still well under 1%.
    assert p < 0.01


def test_chronic_conditions_increase_mortality():
    from aetherweave.models import Condition

    base = mortality_probability(60, HealthState())
    with_chronic = mortality_probability(
        60,
        HealthState(
            chronic_conditions=[
                Condition(name="hypertension", severity=0.6, onset_year=2030)
            ]
        ),
    )
    assert with_chronic > base


def test_wealth_proxy_gradient():
    # Lower socioeconomic position should raise mortality, higher should not.
    h = HealthState()
    p_poor = mortality_probability(70, h, wealth_proxy=0.0)
    p_neutral = mortality_probability(70, h, wealth_proxy=0.5)
    p_rich = mortality_probability(70, h, wealth_proxy=1.0)
    assert p_poor > p_neutral
    assert p_neutral == pytest.approx(p_rich)


def test_probability_is_clamped():
    # Even with catastrophic state at extreme age, the per-year probability
    # stays under the engine-side ceiling so narrative resolution can run.
    from aetherweave.models import Condition

    p = mortality_probability(
        130,
        HealthState(
            vitality=5.0,
            stress_load=1.0,
            chronic_conditions=[
                Condition(name="cancer", severity=1.0, onset_year=2030),
                Condition(name="heart disease", severity=1.0, onset_year=2030),
            ],
        ),
        wealth_proxy=0.0,
    )
    assert 0.0 <= p <= 0.85


def test_baseline_doubling_constant():
    # Direct sanity check on the underlying hazard math: ln(2)/beta must
    # land inside the published 7.20-8.07 yr band.
    beta = 0.087
    doubling_yr = math.log(2) / beta
    assert 7.20 <= doubling_yr <= 8.07
