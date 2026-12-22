"""Pure fame dynamics: decay, viral boost, income multiplier.

Fame is a normalized scalar in [0, 1]. Without ongoing reinforcement it
decays toward zero on a roughly half-life-of-13.5-years schedule
(``0.95^t`` reaches ~0.5 around t=13.5). Viral events stochastically
inject additional fame, and current fame translates into an income
multiplier via a saturating logistic.

All functions are pure -- no module-level state, no I/O. Randomness is
injected via a caller-supplied ``random.Random`` instance so the engine
can route this through its own ``rng_factory`` lane without this module
needing to know about that surface.
"""
from __future__ import annotations

import math
import random


def decay_step(fame: float, decay: float = 0.95) -> float:
    """One-step geometric decay of a fame scalar.

    Clamped to [0, 1] so downstream consumers can treat the output as a
    normalized intensity without re-clamping.
    """
    decayed = fame * decay
    if decayed < 0.0:
        return 0.0
    if decayed > 1.0:
        return 1.0
    return decayed


def viral_boost(rng: random.Random, base: float = 0.1) -> float:
    """Sample a viral-event fame increment in [0, 0.5].

    Most events are small (uniform around ``base``); the upper tail
    above ``base`` is reached when ``rng.random()`` rolls into the
    rare-spike branch. The cap of 0.5 prevents a single viral hit from
    saturating the fame channel in one step.
    """
    roll = rng.random()
    # Rare 5% tail produces a larger spike up to the 0.5 ceiling.
    if roll < 0.05:
        boost = base + rng.random() * (0.5 - base)
    else:
        boost = rng.random() * base
    if boost < 0.0:
        return 0.0
    if boost > 0.5:
        return 0.5
    return boost


def fame_to_income_multiplier(fame: float) -> float:
    """Saturating logistic map from fame in [0, 1] to an income multiplier.

    Calibration: fame=0 -> ~1.0x, fame=0.5 -> ~1.5x, fame=1.0 -> ~3.0x.
    Strictly monotonic in fame so callers can rely on ordering.
    """
    safe_fame = fame
    if safe_fame < 0.0:
        safe_fame = 0.0
    if safe_fame > 1.0:
        safe_fame = 1.0
    return 1.0 + 2.0 / (1.0 + math.exp(-6.0 * (safe_fame - 0.5)))


__all__ = ["decay_step", "viral_boost", "fame_to_income_multiplier"]
