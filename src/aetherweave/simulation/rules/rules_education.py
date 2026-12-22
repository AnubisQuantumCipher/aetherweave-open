"""Pure education-progression rules.

Three-piece deterministic core for schooling and admissions:

- ``school_stage_for_age`` maps a chronological age to one of the canonical
  stages ``"preschool" / "primary" / "secondary" / "tertiary" / "postgrad"``.
  Boundaries follow a typical Western K-12 + university trajectory; the
  function is total over non-negative ages and never returns ``None``.
- ``degree_income_multiplier`` returns a monotone non-decreasing earnings
  multiplier keyed by terminal-degree label. Labels are normalised to
  lowercase so callers don't have to. Unknown labels fall back to ``1.0``
  (no penalty, no bonus) rather than raising — keeps the function pure
  and easy to compose in agent code.
- ``admission_probability`` blends two Big Five traits (conscientiousness
  drives the slope, openness adds a smaller lift) into a per-year admit
  probability. Strictly increasing in conscientiousness for any fixed
  openness/base; clamped to ``[0, 1]``.
"""
from __future__ import annotations


_SCHOOL_STAGE_BOUNDARIES: tuple[tuple[int, str], ...] = (
    (5, "preschool"),
    (11, "primary"),
    (18, "secondary"),
    (22, "tertiary"),
)

_DEGREE_MULTIPLIERS: dict[str, float] = {
    "none": 0.85,
    "high_school": 1.00,
    "associate": 1.10,
    "bachelor": 1.30,
    "master": 1.55,
    "phd": 1.80,
    "professional": 1.90,
}


def school_stage_for_age(age: int) -> str:
    """Map a chronological age (years) to a canonical schooling stage.

    Stages, in order: ``preschool`` (<5), ``primary`` (5-10), ``secondary``
    (11-17), ``tertiary`` (18-21), ``postgrad`` (>=22). Negative ages are
    treated as preschool — the function is total and defensive only at the
    very edge, where any sensible callsite would never pass a negative.
    """
    for upper_exclusive, stage in _SCHOOL_STAGE_BOUNDARIES:
        if age < upper_exclusive:
            return stage
    return "postgrad"


def degree_income_multiplier(degree: str) -> float:
    """Return a Mincer-style earnings multiplier for a terminal degree.

    Strictly increasing along the canonical ladder ``none < high_school <
    associate < bachelor < master < phd < professional``. Unknown labels
    return ``1.0`` so unrecognised inputs neither boost nor penalise.
    """
    return _DEGREE_MULTIPLIERS.get(degree.strip().lower(), 1.0)


def admission_probability(
    conscientiousness: float,
    openness: float,
    base: float = 0.5,
) -> float:
    """Compute a per-application admit probability from two Big Five traits.

    Linear blend ``base + 0.35 * (C - 0.5) + 0.15 * (O - 0.5)`` then clamped
    to ``[0, 1]``. Strictly increasing in conscientiousness (slope 0.35)
    for any fixed openness/base; openness contributes a smaller slope of
    0.15 reflecting the empirical pattern that diligence outweighs
    curiosity in admission outcomes.
    """
    p = base + 0.35 * (conscientiousness - 0.5) + 0.15 * (openness - 0.5)
    if p < 0.0:
        return 0.0
    if p > 1.0:
        return 1.0
    return p


__all__ = [
    "admission_probability",
    "degree_income_multiplier",
    "school_stage_for_age",
]
