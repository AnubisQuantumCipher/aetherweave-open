"""Pure bereavement-decay rules.

Grief intensity follows an exponential decay from a peak immediately
after the loss, asymptoting toward zero over years. Multiple unresolved
griefs compound super-linearly because each fresh wound reopens prior
ones (Stroebe & Schut dual-process: oscillation between loss- and
restoration-orientation breaks down when the bereaved cannot rest in
either lane).

Decay shape
-----------
    intensity(t) = peak * exp(-decay_rate * t)

* At ``t = 0`` the intensity is exactly the peak.
* The half-life is ln(2) / decay_rate. With the default decay_rate of
  0.35, half-life is ~1.98 yr, matching the typical "complicated grief"
  band where intrusive symptoms halve within roughly two years.

Compounding shape
-----------------
    factor(n) = 1.0  if n <= 1
    factor(n) = 1 + (n - 1) * 0.35 + (n - 1) ** 1.4 * 0.08  otherwise

* Single open grief leaves the factor at 1.0 (no compounding penalty).
* Each additional open grief adds a linear weight plus a super-linear
  tail so three concurrent losses compound harder than three serial
  ones would.
"""
from __future__ import annotations

import math


_DEFAULT_DECAY_RATE = 0.35


def grief_intensity_at(years_since_loss: int, peak: float = 0.6) -> float:
    """Exponential decay of grief intensity from ``peak`` at t=0.

    Returns a non-negative float. ``years_since_loss`` is clamped to
    zero so a pre-loss query never inflates intensity above peak.
    """
    t = max(0, years_since_loss)
    return peak * math.exp(-_DEFAULT_DECAY_RATE * t)


def compounding_grief_factor(open_griefs: int) -> float:
    """Multiplicative penalty when multiple griefs remain unresolved.

    One or zero open griefs returns 1.0 (no compounding). Each
    additional grief adds a linear term plus a super-linear tail so
    concurrent losses hit harder than serial ones.
    """
    if open_griefs <= 1:
        return 1.0
    extra = open_griefs - 1
    return 1.0 + extra * 0.35 + (extra ** 1.4) * 0.08
