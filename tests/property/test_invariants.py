"""Property-based invariants for pure rules.

Pure rules must never return out-of-range health values, regardless of
input combinations. We exercise apply_aging_and_lifestyle with random but
legal (age, lifestyle, support) triples.
"""
from __future__ import annotations

import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aetherweave.models import HealthState
from aetherweave.simulation.rules import apply_aging_and_lifestyle


@pytest.mark.property
@given(
    age=st.integers(min_value=0, max_value=100),
    lifestyle=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    support=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=200, deadline=None)
def test_apply_aging_and_lifestyle_respects_bounds(age: int, lifestyle: float, support: float):
    hs = HealthState()
    out = apply_aging_and_lifestyle(hs, age, lifestyle, support, random.Random(0))
    assert 0.0 <= out.vitality <= 100.0
    assert 0.0 <= out.stress_load <= 1.0
    assert 0.0 <= out.mental_stability <= 100.0
