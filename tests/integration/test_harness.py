"""Integration test for the strategy-bot harness.

Keeps the run small (one strategy, one life, 40 years) so it stays inside the
fast-suite budget but still exercises the engine end-to-end through a real
strategy bot.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.sim_harness import STRATEGIES, available_strategies, run_harness


@pytest.mark.integration
def test_run_harness_balanced_smoke(tmp_path: Path) -> None:
    csv_path = tmp_path / "harness.csv"
    out = run_harness(
        strategies=["balanced"],
        lives_per=1,
        years=40,
        base_seed=7,
        csv_path=csv_path,
    )

    assert isinstance(out, dict)
    assert "balanced" in out
    lives = out["balanced"]["lives"]
    assert len(lives) >= 1

    life = lives[0]
    # Sanity on the metric shape — the harness contract the CLI/CSV depend on.
    for key in (
        "strategy",
        "lifespan",
        "cause_of_death",
        "peak_vitality",
        "mean_stress",
        "career_events_count",
        "final_human_capital",
        "event_count",
        "relationship_count",
        "ribbons",
    ):
        assert key in life, f"missing metric {key!r}"

    # CSV must materialize so callers can diff between runs without re-running.
    assert csv_path.exists()
    assert csv_path.stat().st_size > 0
    assert "_meta" in out
    assert out["_meta"]["total_lives"] == 1


@pytest.mark.integration
def test_run_harness_unknown_strategy_raises() -> None:
    with pytest.raises(ValueError):
        run_harness(strategies=["does_not_exist"], lives_per=1, years=5, base_seed=1)


@pytest.mark.integration
def test_strategy_registry_complete() -> None:
    # The five named bots in the design must be wired through STRATEGIES.
    expected = {"family_first", "career_climber", "risk_taker", "hedonist", "balanced"}
    assert expected.issubset(set(available_strategies()))
    for name in expected:
        assert callable(STRATEGIES[name])
