"""Pure religion rules: devotion -> resilience.

Higher devotion confers a stress-buffering resilience bonus and increases
the per-tick probability of observing a religious practice. Both outputs
are monotonic in devotion and clamped to sane ranges.
"""
from __future__ import annotations


def resilience_bonus(devotion: float) -> float:
    """Map devotion in [0,1] to an additive resilience bonus in [0, 0.25].

    Concave (sqrt-shaped) so early devotion yields the largest gains and
    further increases yield diminishing returns. resilience_bonus(0) == 0.
    """
    d = max(0.0, min(1.0, devotion))
    return 0.25 * (d ** 0.5)


def observance_probability(devotion: float) -> float:
    """Per-tick probability that a devotee performs an observance.

    Linear in devotion, with a small floor so even nominal adherents
    occasionally observe. Clamped to [0.02, 0.95].
    """
    d = max(0.0, min(1.0, devotion))
    p = 0.02 + 0.93 * d
    if p < 0.02:
        return 0.02
    if p > 0.95:
        return 0.95
    return p
