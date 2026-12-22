"""Tests for substance severity dynamics + withdrawal relief."""
from __future__ import annotations

from aetherweave.simulation.rules.rules_substance import (
    severity_step,
    withdrawal_relief,
)


def test_severity_step_raises_with_high_stress():
    low = severity_step(0.3, stress_load=0.1, in_recovery=False)
    high = severity_step(0.3, stress_load=0.9, in_recovery=False)
    assert high > low
    assert high > 0.3


def test_in_recovery_slows_growth():
    plain = severity_step(0.4, stress_load=0.7, in_recovery=False)
    recovering = severity_step(0.4, stress_load=0.7, in_recovery=True)
    assert recovering < plain


def test_severity_step_clamped_upper():
    assert severity_step(0.99, stress_load=1.0, in_recovery=False) <= 1.0


def test_severity_step_clamped_lower():
    assert severity_step(0.0, stress_load=0.0, in_recovery=True) >= 0.0


def test_withdrawal_relief_nonnegative():
    assert withdrawal_relief(0.5, days_clean=10) >= 0.0
    assert withdrawal_relief(0.0, days_clean=10) >= 0.0
    assert withdrawal_relief(0.5, days_clean=0) >= 0.0


def test_withdrawal_relief_grows_with_days_clean():
    early = withdrawal_relief(0.6, days_clean=5)
    later = withdrawal_relief(0.6, days_clean=60)
    assert later > early


def test_withdrawal_relief_zero_when_no_severity():
    assert withdrawal_relief(0.0, days_clean=30) == 0.0
