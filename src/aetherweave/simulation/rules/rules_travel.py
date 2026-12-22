"""Pure location-opportunity rules.

Opportunity delta scores the pull of relocating from one location to
another. Relocation cost factor models the friction of moving: marriage
adds household inertia, openness reduces it.
"""
from __future__ import annotations


def opportunity_delta(from_score: float, to_score: float) -> float:
    """Net opportunity gain from relocating `from_score` -> `to_score`.

    Positive when the target location scores higher than the origin.
    """
    return to_score - from_score


def relocation_cost_factor(openness: float, married: bool) -> float:
    """Multiplicative friction cost of relocating, in [0.25, 2.0].

    Marriage adds household inertia (+0.5 baseline). Openness shaves up
    to 0.6 off the cost. Floor at 0.25 so the cost never collapses to
    zero and ceiling at 2.0 so a single trait can't make moves impossible.
    """
    base = 1.5 if married else 1.0
    cost = base - 0.6 * openness
    if cost < 0.25:
        return 0.25
    if cost > 2.0:
        return 2.0
    return cost
