"""Pure macroeconomic rules: recession + boom cycles, asset shocks.

The world tracks a single ``econ_mood`` scalar in [-1.0, +1.0] (Phase B
``WorldState.world_econ_mood``). Negative mood means a contracting economy:
recession probability rises. Positive mood means expansion: a boom
multiplier scales income / asset growth above unity. Asset shocks deliver
fat-tailed multiplicative draws to portfolio values; the recession branch
widens the loss tail.

All functions are pure: no module-level state, deterministic given inputs
plus a caller-supplied ``random.Random``. The engine seeds that Random via
its own ``rng_factory(category=...)``; this module never touches the
factory directly so it stays composable.
"""
from __future__ import annotations

import math
import random


def recession_probability(econ_mood: float) -> float:
    """Yearly probability that the macro state is in recession.

    Logistic in ``-econ_mood`` so that negative mood drives p toward the
    upper asymptote and positive mood drives it toward the lower one.
    Anchored to roughly NBER-style frequencies: at neutral mood (0.0)
    the per-year recession probability is ~14% -- close to the 1854-2020
    US base rate of about one recession every seven years.

    Bounds: strictly within (0.02, 0.65) for any finite mood.
    """
    clamped = max(-1.0, min(1.0, econ_mood))
    raw = 1.0 / (1.0 + math.exp(4.0 * clamped + 1.8))
    return 0.02 + (0.65 - 0.02) * raw


def boom_multiplier(econ_mood: float) -> float:
    """Multiplicative scalar applied to asset / income growth during booms.

    Returns 1.0 + 0.20 * max(0, econ_mood)^1.4. Strictly equals 1.0 when
    mood is non-positive (recessionary or neutral) and rises convexly up
    to 1.20 at full boom. The 1.4 exponent makes mild optimism cheap and
    full euphoria expensive, matching late-cycle asset-price stretches.
    """
    if econ_mood <= 0.0:
        return 1.0
    capped = min(1.0, econ_mood)
    return 1.0 + 0.20 * (capped**1.4)


def asset_shock_factor(rng: random.Random, recession_active: bool) -> float:
    """Draw a single-year multiplicative asset-portfolio shock.

    Expansion regime: lognormal-flavored draw centered above 1.0 with
    moderate volatility; truncated to [0.55, 1.65].

    Recession regime: same center pulled down and the loss tail widened;
    truncated to [0.35, 1.25].

    Truncation is hard rather than soft so a single bad year never wipes
    a portfolio to zero -- successive bad years still compound.
    """
    if recession_active:
        center = -0.08
        spread = 0.18
        lo = 0.35
        hi = 1.25
    else:
        center = 0.04
        spread = 0.12
        lo = 0.55
        hi = 1.65

    raw = math.exp(rng.gauss(center, spread))
    if raw < lo:
        return lo
    if raw > hi:
        return hi
    return raw


__all__ = [
    "recession_probability",
    "boom_multiplier",
    "asset_shock_factor",
]
