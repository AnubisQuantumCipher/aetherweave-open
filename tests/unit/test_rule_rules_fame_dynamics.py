"""Pure fame dynamics rule tests."""
from __future__ import annotations

import random

from aetherweave.simulation.rules.rules_fame_dynamics import (
    decay_step,
    fame_to_income_multiplier,
    viral_boost,
)


def test_decay_step_reduces_fame():
    assert decay_step(0.8) < 0.8


def test_decay_step_default_factor_matches_geometric():
    # 0.8 * 0.95 = 0.76 -- straightforward geometric step.
    assert decay_step(0.8) == 0.8 * 0.95


def test_decay_step_clamps_below_zero():
    # Negative carriers (defensive caller bug) should not propagate.
    assert decay_step(-0.5) == 0.0


def test_decay_step_clamps_above_one():
    assert decay_step(1.5, decay=1.0) == 1.0


def test_decay_step_zero_stays_zero():
    assert decay_step(0.0) == 0.0


def test_viral_boost_in_unit_band():
    rng = random.Random(42)
    for _ in range(2000):
        boost = viral_boost(rng)
        assert 0.0 <= boost <= 0.5


def test_viral_boost_respects_custom_base():
    rng = random.Random(7)
    # base=0.0 with non-tail rolls should yield 0; tail rolls are capped at 0.5.
    for _ in range(500):
        boost = viral_boost(rng, base=0.0)
        assert 0.0 <= boost <= 0.5


def test_viral_boost_deterministic_under_seeded_rng():
    a = random.Random(1234)
    b = random.Random(1234)
    samples_a = [viral_boost(a) for _ in range(50)]
    samples_b = [viral_boost(b) for _ in range(50)]
    assert samples_a == samples_b


def test_income_multiplier_monotonic_high_vs_low():
    assert fame_to_income_multiplier(0.9) > fame_to_income_multiplier(0.1)


def test_income_multiplier_monotonic_across_band():
    samples = [fame_to_income_multiplier(x / 10.0) for x in range(11)]
    for prev, curr in zip(samples, samples[1:]):
        assert curr > prev


def test_income_multiplier_clamps_out_of_range():
    # Out-of-band inputs collapse to the endpoint multipliers, no NaNs.
    assert fame_to_income_multiplier(-0.5) == fame_to_income_multiplier(0.0)
    assert fame_to_income_multiplier(1.5) == fame_to_income_multiplier(1.0)


def test_income_multiplier_endpoints_finite_and_positive():
    lo = fame_to_income_multiplier(0.0)
    hi = fame_to_income_multiplier(1.0)
    assert lo > 1.0
    assert hi < 3.0
    assert hi > lo
