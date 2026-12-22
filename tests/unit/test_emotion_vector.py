"""Unit tests for EmotionVector — the 7-axis Plutchik mood model."""
from __future__ import annotations

import pytest

from aetherweave.models import EmotionVector
from aetherweave.models.emotion import (
    EMOTION_DECAY_PER_YEAR,
    EMOTION_DELTA_CAP,
)


def test_default_vector_is_zero_and_neutral() -> None:
    v = EmotionVector()
    for axis in EmotionVector.axes():
        assert getattr(v, axis) == 0.0
    assert v.dominant() == ("neutral", 0.0)
    assert v.total_intensity() == 0.0


def test_apply_delta_clamps_to_unit_band() -> None:
    v = EmotionVector(joy=0.8)
    # Try to push +1.5 — should clamp at EMOTION_DELTA_CAP per delta, then
    # at 1.0 on the final value.
    v.apply_delta({"joy": 1.5})
    assert v.joy <= 1.0
    # Per-delta cap means a single push can never exceed EMOTION_DELTA_CAP.
    v2 = EmotionVector()
    v2.apply_delta({"fear": 1.0})
    assert v2.fear == pytest.approx(EMOTION_DELTA_CAP)


def test_apply_delta_negative_clamps_to_zero() -> None:
    v = EmotionVector(sadness=0.3)
    v.apply_delta({"sadness": -0.9})
    assert v.sadness == 0.0


def test_apply_delta_unknown_axis_silently_ignored() -> None:
    v = EmotionVector(joy=0.5)
    v.apply_delta({"NotARealEmotion": 0.4, "joy": 0.1})
    assert v.joy == pytest.approx(0.6)


def test_decay_reduces_all_axes_proportionally() -> None:
    v = EmotionVector(joy=0.5, sadness=0.4, anger=0.3)
    pre_total = v.total_intensity()
    v.decay()
    # Each axis multiplied by the decay factor.
    assert v.joy == pytest.approx(0.5 * EMOTION_DECAY_PER_YEAR)
    assert v.sadness == pytest.approx(0.4 * EMOTION_DECAY_PER_YEAR)
    assert v.total_intensity() < pre_total


def test_decay_floors_at_epsilon() -> None:
    v = EmotionVector(joy=0.005)
    v.decay()
    # Below epsilon floor → snapped to exactly 0.
    assert v.joy == 0.0


def test_dominant_breaks_ties_by_canonical_axis_order() -> None:
    """When two axes are exactly equal, the canonical ordering (joy
    first) wins. Tests determinism of the tiebreaker."""
    v = EmotionVector(joy=0.4, sadness=0.4, anger=0.4)
    axis, intensity = v.dominant()
    assert axis == "joy"
    assert intensity == 0.4


def test_dominant_neutral_when_all_zero() -> None:
    v = EmotionVector()
    assert v.dominant() == ("neutral", 0.0)


def test_total_intensity_l1_sum() -> None:
    v = EmotionVector(joy=0.2, sadness=0.3, anger=0.1)
    assert v.total_intensity() == pytest.approx(0.6)


def test_decay_idempotent_at_zero() -> None:
    v = EmotionVector()
    for _ in range(100):
        v.decay()
    for axis in EmotionVector.axes():
        assert getattr(v, axis) == 0.0


def test_repeated_decay_drives_toward_zero() -> None:
    v = EmotionVector(joy=0.9)
    for _ in range(50):
        v.decay()
    # After 50 years (rate 0.88), joy = 0.9 * 0.88^50 ≈ 1.5e-3 — well
    # below the epsilon floor, so clamped to 0.
    assert v.joy == 0.0


def test_apply_delta_then_decay_compounds() -> None:
    """Mixed sequence test: a delta pushes joy up; a decade of decays
    pulls it back. Final intensity reflects both."""
    v = EmotionVector()
    v.apply_delta({"joy": 0.4})
    for _ in range(10):
        v.decay()
    # 0.4 * 0.88^10 = 0.4 * 0.279 = 0.111 — well above epsilon, so
    # it survives.
    assert 0.05 < v.joy < 0.2
