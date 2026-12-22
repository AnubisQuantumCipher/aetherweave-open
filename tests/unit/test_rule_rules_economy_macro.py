"""Tests for macroeconomic recession/boom/asset-shock rules."""
from __future__ import annotations

import random

from aetherweave.simulation.rules.rules_economy_macro import (
    asset_shock_factor,
    boom_multiplier,
    recession_probability,
)


def test_recession_probability_higher_when_mood_negative():
    p_bad = recession_probability(-0.8)
    p_good = recession_probability(0.8)
    assert p_bad > p_good


def test_recession_probability_monotonic_decreasing_in_mood():
    samples = [-1.0, -0.5, 0.0, 0.5, 1.0]
    probs = [recession_probability(m) for m in samples]
    for earlier, later in zip(probs, probs[1:]):
        assert later < earlier


def test_recession_probability_bounded():
    for m in (-5.0, -1.0, 0.0, 1.0, 5.0):
        p = recession_probability(m)
        assert 0.0 < p < 1.0


def test_boom_multiplier_neutral_or_negative_is_one():
    assert boom_multiplier(0.0) == 1.0
    assert boom_multiplier(-0.3) == 1.0
    assert boom_multiplier(-1.0) == 1.0


def test_boom_multiplier_positive_mood_above_one():
    assert boom_multiplier(0.1) > 1.0
    assert boom_multiplier(0.5) > 1.0
    assert boom_multiplier(1.0) > 1.0


def test_boom_multiplier_monotonic_in_positive_mood():
    a = boom_multiplier(0.2)
    b = boom_multiplier(0.6)
    c = boom_multiplier(1.0)
    assert a < b < c


def test_boom_multiplier_capped_at_full_boom():
    # ceiling: 1.0 + 0.20 = 1.20 at mood == 1.0
    assert boom_multiplier(1.0) <= 1.20 + 1e-9
    # mood > 1.0 is clamped before exponentiation, so doesn't exceed cap
    assert boom_multiplier(5.0) <= 1.20 + 1e-9


def test_asset_shock_factor_in_expansion_range():
    rng = random.Random(7)
    for _ in range(500):
        f = asset_shock_factor(rng, recession_active=False)
        assert 0.55 <= f <= 1.65


def test_asset_shock_factor_in_recession_range():
    rng = random.Random(11)
    for _ in range(500):
        f = asset_shock_factor(rng, recession_active=True)
        assert 0.35 <= f <= 1.25


def test_asset_shock_factor_recession_mean_below_expansion():
    rng_a = random.Random(2026)
    rng_b = random.Random(2026)
    n = 2000
    boom_avg = sum(asset_shock_factor(rng_a, recession_active=False) for _ in range(n)) / n
    bust_avg = sum(asset_shock_factor(rng_b, recession_active=True) for _ in range(n)) / n
    assert bust_avg < boom_avg


def test_asset_shock_factor_deterministic_for_same_seed():
    rng_a = random.Random(99)
    rng_b = random.Random(99)
    seq_a = [asset_shock_factor(rng_a, recession_active=False) for _ in range(10)]
    seq_b = [asset_shock_factor(rng_b, recession_active=False) for _ in range(10)]
    assert seq_a == seq_b
