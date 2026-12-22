"""Pure crime + sentencing rules.

Closed-form probabilities and sentence length math used by the crime agent.
Pure functions, no I/O, no module-level state.

caught_probability
------------------
    p_caught = clip(base + 0.55 * severity * strictness_factor, 0.02, 0.98)

* ``severity`` is a 0..1 offense severity (0 = petty, 1 = capital).
* ``jurisdiction_strictness`` is a 0..1 policing/enforcement intensity proxy.
  At 0.5 (neutral) the multiplier is 1.0; the band [0, 1] spans 0.5..1.5.
* Monotonic non-decreasing in both axes; clamped to [0.02, 0.98] so neither
  perfect impunity nor certain capture ever leaks downstream.

sentence_years
--------------
    years = floor(0.4 + 35 * severity^1.6)

* Convex in severity so petty offenses stay short while violent felonies
  carry decades. Returns an integer >= 0; trivial severities round to 0.

recidivism_probability
----------------------
    p_recid = 1 - (1 - 0.35) * exp(-0.18 * (prior_count - 1)) for prior_count >= 1
    p_recid = 0.15 for prior_count == 0 (first-offender base rate)

* Asymptote ~0.78 after many priors; monotonic strictly non-decreasing in
  ``prior_count``. The first-offender baseline is below the post-conviction
  rate so the function is strictly increasing across the whole domain.
"""
from __future__ import annotations

import math


_FIRST_OFFENDER_BASE = 0.15
_POST_CONVICTION_FLOOR = 0.35
_RECID_ASYMPTOTE = 0.78
_RECID_DECAY = 0.18


def caught_probability(severity: float, jurisdiction_strictness: float = 0.5) -> float:
    """Per-offense probability the offender is caught.

    Monotonic non-decreasing in both ``severity`` and ``jurisdiction_strictness``.
    Clamped to [0.02, 0.98].
    """
    sev = max(0.0, min(1.0, severity))
    strict = max(0.0, min(1.0, jurisdiction_strictness))
    strictness_factor = 0.5 + strict
    base = 0.08
    p = base + 0.55 * sev * strictness_factor
    if p < 0.02:
        return 0.02
    if p > 0.98:
        return 0.98
    return p


def sentence_years(severity: float) -> int:
    """Sentence length in whole years for an offense of given severity.

    Convex in severity. Returns a non-negative integer.
    """
    sev = max(0.0, min(1.0, severity))
    years = 0.4 + 35.0 * (sev ** 1.6)
    return int(math.floor(years))


def recidivism_probability(prior_count: int) -> float:
    """Probability the offender reoffends within the standard follow-up window.

    Strictly non-decreasing in ``prior_count``. First offenders sit at a
    base rate below the post-conviction floor; subsequent priors close
    exponentially toward the asymptote.
    """
    n = max(0, prior_count)
    if n == 0:
        return _FIRST_OFFENDER_BASE
    gap = _RECID_ASYMPTOTE - _POST_CONVICTION_FLOOR
    p = _RECID_ASYMPTOTE - gap * math.exp(-_RECID_DECAY * (n - 1))
    if p < 0.0:
        return 0.0
    if p > 1.0:
        return 1.0
    return p
