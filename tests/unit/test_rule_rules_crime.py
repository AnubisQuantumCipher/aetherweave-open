"""Pure-math tests for crime + sentencing rules."""
from __future__ import annotations

import pytest

from aetherweave.simulation.rules.rules_crime import (
    caught_probability,
    recidivism_probability,
    sentence_years,
)


def test_caught_probability_monotonic_in_severity():
    previous = -1.0
    for sev in (0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0):
        p = caught_probability(sev)
        assert p > previous, f"severity {sev} did not raise caught probability"
        previous = p


def test_caught_probability_monotonic_in_strictness():
    previous = -1.0
    for strict in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        p = caught_probability(0.5, jurisdiction_strictness=strict)
        assert p >= previous
        previous = p


def test_caught_probability_clamped():
    assert 0.02 <= caught_probability(0.0, jurisdiction_strictness=0.0) <= 0.98
    assert 0.02 <= caught_probability(1.0, jurisdiction_strictness=1.0) <= 0.98


def test_caught_probability_default_strictness_neutral():
    p_default = caught_probability(0.5)
    p_explicit = caught_probability(0.5, jurisdiction_strictness=0.5)
    assert p_default == pytest.approx(p_explicit)


def test_sentence_years_nonnegative():
    for sev in (0.0, 0.05, 0.2, 0.5, 0.8, 1.0):
        assert sentence_years(sev) >= 0


def test_sentence_years_returns_int():
    assert isinstance(sentence_years(0.5), int)


def test_sentence_years_monotonic():
    previous = -1
    for sev in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        years = sentence_years(sev)
        assert years >= previous
        previous = years


def test_sentence_years_convex_capital_band():
    # A capital-severity offense carries multiple decades; petty offenses round to 0.
    assert sentence_years(0.0) == 0
    assert sentence_years(1.0) >= 20


def test_recidivism_increases_with_prior_count():
    previous = -1.0
    for n in (0, 1, 2, 3, 5, 10, 20):
        p = recidivism_probability(n)
        assert p > previous, f"prior_count {n} did not raise recidivism"
        previous = p


def test_recidivism_first_offender_below_post_conviction():
    assert recidivism_probability(0) < recidivism_probability(1)


def test_recidivism_bounded():
    for n in (0, 1, 100):
        p = recidivism_probability(n)
        assert 0.0 <= p <= 1.0


def test_recidivism_handles_negative_priors():
    # Defensive: callers passing a negative count get the first-offender base.
    assert recidivism_probability(-3) == recidivism_probability(0)
