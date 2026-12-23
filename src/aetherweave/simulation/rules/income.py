"""Mincer earnings function + yearly finances tick.

The Mincer (1974) human-capital earnings model relates log-wages to
schooling and a quadratic in work experience. We use it as the
deterministic core of annual income; stochastic shocks live upstream in
career/event agents and arrive as multiplicative adjustments to the
returned wage if desired.

Reference parameters (rough US-average calibration):
- ``w0`` baseline wage at zero education, zero experience: 30 000.
- ``rho`` return to schooling per year: 0.10 (~10% / year).
- ``beta1`` linear experience coefficient: 0.04.
- ``beta2`` quadratic experience coefficient: -0.0006 — peaks earnings
  around 33-35 years of experience.
"""
from __future__ import annotations

import math

from aetherweave.models.finances import FinancesState


def mincer_annual_income(
    education_years: float,
    work_experience_years: float,
    w0: float = 30000.0,
    rho: float = 0.10,
    beta1: float = 0.04,
    beta2: float = -0.0006,
) -> float:
    """Mincer log-wage earnings function.

    ln(w) = ln(w0) + rho * S + beta1 * X + beta2 * X^2

    where S is years of schooling and X is years of potential work
    experience. Returns the exponentiated wage in nominal currency.
    """
    log_wage = (
        math.log(w0)
        + rho * education_years
        + beta1 * work_experience_years
        + beta2 * work_experience_years * work_experience_years
    )
    return math.exp(log_wage)


def tick_finances(
    finances: FinancesState,
    *,
    real_estate_appreciation: float = 0.03,
    savings_rate_personal: float = 0.10,
    real_estate_noise: float = 0.0,
) -> tuple[FinancesState, bool]:
    """Advance one fiscal year. Returns (new_finances, bankruptcy_triggered).

    Mechanics:
    - Annual income is recomputed via Mincer from education + experience.
    - A fraction ``savings_rate_personal`` of income flows into liquid
      savings; the remainder is consumed and not modeled here.
    - Liquid savings earn ~2% passive return (broad-market proxy).
    - Real estate appreciates at ``real_estate_appreciation`` (plus
      optional caller-supplied noise term).
    - Depreciating assets (vehicles, electronics) lose 10% per year.
    - Outstanding debt accrues at ``debt_rate``.
    - Bankruptcy triggers when debt exceeds 5x annual income AND liquid
      savings are non-positive.
    """
    # Historical standalone calculator; never an authorized mutation of
    # canonical accounts. The live budget agent uses exact postings instead.
    if finances.money_cents is not None:
        raise ValueError("Legacy finance calculator cannot mutate canonical balances")
    income = mincer_annual_income(
        finances.education_years,
        finances.work_experience_years,
    )

    new_liquid = finances.liquid_savings * 1.02 + income * savings_rate_personal
    new_real_estate = finances.real_estate_value * (
        1.0 + real_estate_appreciation + real_estate_noise
    )
    new_depreciating = finances.depreciating_assets * 0.90
    new_debt = finances.debt_principal * (1.0 + finances.debt_rate)

    bankruptcy = new_debt > 5.0 * income and new_liquid <= 0.0

    advanced = FinancesState(
        liquid_savings=new_liquid,
        real_estate_value=max(0.0, new_real_estate),
        depreciating_assets=max(0.0, new_depreciating),
        debt_principal=max(0.0, new_debt),
        debt_rate=finances.debt_rate,
        education_years=finances.education_years,
        work_experience_years=min(70.0, finances.work_experience_years + 1.0),
        annual_income=income,
    )
    return advanced, bankruptcy


__all__ = ["mincer_annual_income", "tick_finances"]
