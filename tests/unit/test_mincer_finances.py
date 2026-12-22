"""Phase 1 Mincer earnings + finances tick tests."""
from __future__ import annotations

import math

from aetherweave.models.finances import FinancesState
from aetherweave.simulation.rules.income import (
    mincer_annual_income,
    tick_finances,
)


def test_mincer_baseline_high_school():
    """12 years of schooling, no experience: w0 * exp(rho*12)."""
    wage = mincer_annual_income(12.0, 0.0)
    expected = 30000.0 * math.exp(0.10 * 12.0)
    assert math.isclose(wage, expected, rel_tol=1e-9)
    assert wage > 30000.0  # schooling premium present


def test_mincer_more_schooling_pays_more():
    """College beats high school at zero experience."""
    hs = mincer_annual_income(12.0, 0.0)
    college = mincer_annual_income(16.0, 0.0)
    grad = mincer_annual_income(20.0, 0.0)
    assert college > hs
    assert grad > college


def test_mincer_experience_quadratic_peak():
    """With beta1=0.04, beta2=-0.0006, peak is at X = -beta1/(2*beta2) ~ 33.33."""
    wages = {x: mincer_annual_income(16.0, float(x)) for x in (0, 10, 20, 30, 35, 40, 50, 60)}
    peak_x = max(wages, key=lambda k: wages[k])
    assert peak_x in (30, 35), f"expected peak near 33-35 yrs, got {peak_x}"
    # Earnings near the peak should exceed both endpoints.
    assert wages[35] > wages[0]
    assert wages[35] > wages[60]


def test_finances_net_worth_property():
    f = FinancesState(
        liquid_savings=10_000.0,
        real_estate_value=200_000.0,
        depreciating_assets=15_000.0,
        debt_principal=50_000.0,
    )
    assert f.net_worth == 175_000.0


def test_tick_grows_savings_when_debt_free():
    """A clean balance sheet with a college education accrues savings."""
    f = FinancesState(
        liquid_savings=1_000.0,
        education_years=16.0,
        work_experience_years=5.0,
    )
    advanced, bankrupt = tick_finances(f)
    assert not bankrupt
    assert advanced.annual_income > 0.0
    assert advanced.liquid_savings > f.liquid_savings
    assert advanced.work_experience_years == 6.0
    assert advanced.debt_principal == 0.0


def test_tick_depreciates_assets_and_accrues_debt():
    f = FinancesState(
        liquid_savings=500.0,
        depreciating_assets=20_000.0,
        debt_principal=10_000.0,
        debt_rate=0.05,
        education_years=12.0,
        work_experience_years=10.0,
    )
    advanced, _ = tick_finances(f)
    assert math.isclose(advanced.depreciating_assets, 18_000.0, rel_tol=1e-9)
    assert math.isclose(advanced.debt_principal, 10_500.0, rel_tol=1e-9)


def test_tick_appreciates_real_estate():
    f = FinancesState(
        real_estate_value=300_000.0,
        education_years=12.0,
        work_experience_years=10.0,
    )
    advanced, _ = tick_finances(f, real_estate_appreciation=0.04)
    assert math.isclose(advanced.real_estate_value, 312_000.0, rel_tol=1e-9)


def test_high_debt_triggers_bankruptcy():
    """Debt > 5x income AND liquid <= 0 triggers bankruptcy."""
    # mincer(12, 0) ~ 99,602; 5x ~ 498,012. Use debt > that.
    f = FinancesState(
        liquid_savings=0.0,
        debt_principal=800_000.0,
        debt_rate=0.05,
        education_years=12.0,
        work_experience_years=0.0,
    )
    _, bankrupt = tick_finances(f, savings_rate_personal=0.0)
    assert bankrupt is True


def test_modest_debt_no_bankruptcy():
    """Debt below the 5x threshold does not trigger bankruptcy."""
    f = FinancesState(
        liquid_savings=5_000.0,
        debt_principal=50_000.0,
        debt_rate=0.05,
        education_years=16.0,
        work_experience_years=10.0,
    )
    _, bankrupt = tick_finances(f)
    assert bankrupt is False
