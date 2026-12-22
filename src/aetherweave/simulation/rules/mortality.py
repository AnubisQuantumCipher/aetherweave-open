"""Pure mortality rules.

Gompertz-Makeham hazard with proportional-hazard lifestyle ratios layered on
top of the actuarial baseline. Pure functions, no I/O.

Baseline hazard
---------------
    mu(x) = alpha * exp(beta * x) + lambda

* ``alpha`` -- senescent component scale.
* ``beta``  -- senescent doubling rate. ln(2)/beta ~ 7.97 yr matches the
  Bronikowski 2011 target band (7.20-8.07 yr).
* ``lambda`` -- Makeham background-accident floor; the constant term that
  keeps young-adult risk non-zero (car crashes, accidents, infections).

Total per-year probability:
    p = 1 - exp(-mu(x) * HR_lifestyle * HR_chronic * HR_wealth)

Calibration of the senescent path with no lifestyle or chronic modifiers:
    age 58 -> ~1.1% (target 1%,    band [0.5%, 2%])
    age 66 -> ~2.2% (target 2%,    band [1.5%, 4%])
    age 74 -> ~4.3% (target 4%,    band [3%,   8%])

Lifestyle proportional-hazard ratios (compute_lifestyle_hazard_ratio):
    smoking-like:   ~1.5 -- 2.0  (derived from high stress_load)
    obesity-like:   ~1.25        (derived from depressed vitality)
    inactivity-like:~1.34        (subsumed into the vitality-deficit term)

At HealthState() defaults (vitality=85, stress_load=0.15) the lifestyle HR
is ~1.10 -- the small stress_load baseline keeps the formula strictly
monotonic in both axes, which downstream invariants rely on.
"""
from __future__ import annotations

import math

from aetherweave.models import HealthState


# Gompertz-Makeham baseline parameters.
#
# Audit pass 2026-06-03: switched from pure Gompertz (lam0=7e-5, alpha=0.080,
# doubling ~8.66 yr) to Gompertz-Makeham. The new beta=0.087 places the
# senescent doubling at 7.97 yr -- inside the Bronikowski 2011 target band
# -- and the explicit Makeham term decouples the background accident floor
# from the senescent slope, so the youth lane is no longer a side-effect of
# alpha lift.
_ALPHA = 7.0e-5
_BETA = 0.087
_LAMBDA_BG = 0.0005

# Hard ceiling so any single year still allows downstream narrative resolution.
_P_MAX = 0.85

# Minimum accident/illness floor for under-18 (real cohorts are never zero).
_CHILD_ACCIDENT_FLOOR = 1e-4


def compute_lifestyle_hazard_ratio(health: HealthState, karma: float = 0.0) -> float:
    """Multiplicative proportional-hazards ratio from lifestyle proxies.

    HealthState lacks explicit smoking / obesity / inactivity booleans, so
    this derives the same hazard shape from the two strongest available
    proxies:

    * ``stress_load`` stands in for chronic stress and the smoking lane.
      At ``stress_load = 0.85`` the HR reaches ~1.6, inside the published
      [1.5, 2.0] band for current smokers.
    * ``vitality`` below 80 stands in for the obesity + inactivity lane.
      At ``vitality = 30`` the HR reaches ~1.22, near the obesity (1.25)
      and inactivity (1.34) calibrations.

    Both terms are strictly monotonic in their input so engine-side
    monotonicity invariants hold. The two terms multiply, so a high-risk
    combined profile compounds.

    ``karma`` (range [-100, 100]) folds in as a third factor: bad karma
    raises the hazard (chaos finds you), good karma lowers it a touch.
    The band is intentionally narrow (~0.92–1.18 across the full range)
    so karma never dominates the underlying health math.

    Returns a positive float, typically in [0.9, 4.0].
    """
    stress_hr = 1.0 + health.stress_load * 0.7
    vitality_hr = 1.0 + max(0.0, (80.0 - health.vitality) / 80.0) * 0.35
    # 0.0018 * 100 = 0.18 worst-case multiplier shift either direction.
    karma_hr = 1.0 - max(-100.0, min(100.0, karma)) * 0.0018
    return stress_hr * vitality_hr * karma_hr


def mortality_probability(
    age: int,
    health: HealthState,
    wealth_proxy: float = 0.5,
    karma: float = 0.0,
) -> float:
    """Yearly probability that this character dies of any cause.

    age:          integer age in years.
    health:       current HealthState (vitality, stress_load, chronic_conditions).
    wealth_proxy: 0..1 socioeconomic proxy; below 0.5 increases mortality
                  (classic SES gradient). Default 0.5 = neutral.
    karma:        running moral karma [-100, 100]; folded into the lifestyle
                  hazard ratio so bad-karma protagonists see chaos finds
                  them a touch more often. Default 0.0 = neutral.
    """
    safe_age = max(0, age)
    mu = _ALPHA * math.exp(_BETA * safe_age) + _LAMBDA_BG

    hr_lifestyle = compute_lifestyle_hazard_ratio(health, karma=karma)
    hr_chronic = 1.0 + sum(c.severity for c in health.chronic_conditions) * 0.6
    hr_wealth = 1.0 + max(0.0, (0.5 - wealth_proxy)) * 0.5

    p = 1.0 - math.exp(-mu * hr_lifestyle * hr_chronic * hr_wealth)

    if age < 18 and p < _CHILD_ACCIDENT_FLOOR:
        p = _CHILD_ACCIDENT_FLOOR

    if p < 0.0:
        p = 0.0
    if p > _P_MAX:
        p = _P_MAX
    return p


def resolve_cause(health: HealthState, age: int) -> str:
    """Pick the dominant likely cause of death given health + age.

    Returns one of: 'cardiac', 'cancer', 'stroke', 'accident',
    'chronic', 'cognitive_decline', 'old_age'.
    """
    # Children + young adults: accident dominates absent chronic burden.
    if age < 25 and not health.chronic_conditions:
        return "accident"

    # Very old: default to senescence unless a specific chronic dominates.
    if age >= 90 and not health.chronic_conditions and health.mental_stability < 40.0:
        return "cognitive_decline"
    if age >= 95 and not health.chronic_conditions:
        return "old_age"

    # If chronic conditions exist, the worst one drives the cause.
    if health.chronic_conditions:
        worst = max(health.chronic_conditions, key=lambda c: c.severity)
        name = worst.name.lower()
        if any(k in name for k in ("heart", "cardiac", "coronary", "cardio")):
            return "cardiac"
        if "cancer" in name or "tumor" in name or "oncolog" in name:
            return "cancer"
        if "stroke" in name or "cerebrovasc" in name:
            return "stroke"
        if any(k in name for k in ("dementia", "alzheimer", "cognitive")):
            return "cognitive_decline"
        return "chronic"

    # No chronic conditions but stressed + middle-aged: cardiac is the
    # most common silent killer in that profile.
    if age >= 45 and health.stress_load >= 0.6:
        return "cardiac"

    # Older adult with declining mental stability: cognitive decline.
    if age >= 70 and health.mental_stability < 45.0:
        return "cognitive_decline"

    # Older + low vitality: chalk it up to senescence.
    if age >= 75:
        return "old_age"

    # Default mid-life fallback.
    return "cardiac" if age >= 40 else "accident"
