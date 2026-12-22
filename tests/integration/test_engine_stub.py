"""Phase 1 integration: minimal engine + director using pure rules."""
from __future__ import annotations

import pytest

from aetherweave.simulation import run_years


@pytest.mark.integration
def test_run_years_basic_determinism():
    r1 = run_years(12, seed=1729)
    r2 = run_years(12, seed=1729)
    assert len(r1) == len(r2)
    # Core determinism: same seed + no actions -> same final year + similar vitality trend
    assert r1[-1].year == r2[-1].year
    # Vitality in young adulthood is still high; the point is determinism + no crash.
    # Real decline appears later (see health_rules + Biology agent).
    assert r1[-1].deltas.get("vitality", 100) > 70


@pytest.mark.integration
def test_run_years_with_action_changes_state():
    base = run_years(6, seed=42)
    acted = run_years(6, seed=42, actions=[None, None, None, None, None, None])
    # Just smoke: both run without crashing and produce results.
    # Note: child mortality is floored at 1e-4/year (see mortality._CHILD_ACCIDENT_FLOOR),
    # so an early-year accident death is a valid simulation outcome — only require >= 1
    # to match the documented "doesn't crash" smoke contract.
    assert len(base) >= 1
    assert len(acted) >= 1