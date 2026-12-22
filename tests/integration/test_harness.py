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


@pytest.mark.integration
@pytest.mark.parametrize("status", ["hospitalized", "incarcerated"])
def test_harness_restricted_turn_uses_recovery_and_committed_metrics(monkeypatch, status):
    from aetherweave.models import ActionIntent, CrimeRecord
    from aetherweave.models.health import Condition
    from aetherweave.simulation import engine
    from aetherweave.simulation.life_context import derive_life_context
    from scripts import sim_harness

    world = engine.create_initial_world(42)
    prot = world.protagonist()
    prot.birth_year = world.current_year - 22
    if status == "hospitalized":
        prot.health.chronic_conditions = [Condition(name="fixture", severity=.95, onset_year=world.current_year)]
    else:
        prot.criminal_history = [CrimeRecord(year=world.current_year, kind="fixture", caught=True, sentence_years=4)]
    assert derive_life_context(world).status == status
    monkeypatch.setattr(sim_harness, "create_initial_world", lambda seed: world)
    monkeypatch.setattr(engine, "mortality_probability", lambda *args, **kwargs: 0.0)
    selected = []
    original = engine.Director.run_year

    def inspect(director, action):
        selected.append(action.category)
        return original(director, action)

    monkeypatch.setattr(engine.Director, "run_year", inspect)
    metrics, final, _, _ = sim_harness.run_single_life_detailed(
        "fixture", lambda *args: ActionIntent(category="career", description="Career", intensity=1.0),
        years=1, seed=42, life_idx=0,
    )
    assert selected == ["health"]
    assert metrics["years_run"] == 1 and metrics["restricted_substitutions"] == 1
    current = final.protagonist()
    assert current is not prot
    assert metrics["final_human_capital"] == round(float(current.career.human_capital), 2)
    assert metrics["mean_stress"] == round((prot.health.stress_load + current.health.stress_load) / 2, 4)


@pytest.mark.integration
def test_harness_uses_committed_career_and_health_metrics():
    from scripts import sim_harness

    metrics, world, _, _ = sim_harness.run_single_life_detailed(
        "career_climber", STRATEGIES["career_climber"], years=30, seed=42, life_idx=0,
    )
    current = world.protagonist()
    assert metrics["final_human_capital"] == round(float(current.career.human_capital), 2)
    assert metrics["career_events_count"] == len(current.career.history)
    assert metrics["peak_vitality"] >= round(float(current.health.vitality), 2)
    assert current.career.human_capital != 35


@pytest.mark.integration
def test_harness_does_not_swallow_unrelated_turn_failure(monkeypatch):
    from aetherweave.simulation import engine
    from scripts import sim_harness

    def fail(*args):
        raise engine.TurnAbortedError("fixture failure")
    monkeypatch.setattr(engine.Director, "run_year", fail)
    with pytest.raises(engine.TurnAbortedError, match="fixture failure"):
        sim_harness.run_single_life_detailed("balanced", STRATEGIES["balanced"], 2, 42, 0)
