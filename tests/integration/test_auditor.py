"""Integration test for the internal auditor.

Runs the smallest possible cohort (one strategy, one life, ~30 years) so
the fast suite budget is preserved while still exercising the auditor
end-to-end — strategy harness, ribbon evaluation, determinism re-check,
and the markdown rendering. The full 5x4 90-year sweep is run on demand
via ``aetherweave audit``; that's not appropriate for the test suite.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.auditor import (
    _bucketize_causes,
    _classify_cause,
    _detect_solved_strategy,
    _evaluate_ribbon_distribution,
    run_audit,
)


@pytest.mark.integration
def test_auditor_writes_report(tmp_path: Path) -> None:
    report_dir = tmp_path / "reports"
    result = run_audit(
        seed_base=4242,
        lives_per=1,
        years=30,
        report_dir=report_dir,
        strategy_names=["balanced"],
    )
    report_path = result["report_path"]
    assert report_path.exists(), "audit report must materialize on disk"
    assert report_path.stat().st_size > 0
    text = report_path.read_text(encoding="utf-8")
    # The six report sections are the auditor's public contract — if a future
    # refactor drops one, this test catches it. We don't assert on the
    # exact numbers (they're seed-dependent) — only on the section presence.
    for section_heading in (
        "# AetherWeave Internal Audit",
        "## Per-strategy means",
        "## 1. Degenerate loops",
        "## 2. Solved strategy",
        "## 3. Death-cause balance",
        "## 4. Ribbon distribution",
        "## 5. Determinism re-check",
        "## 6. Suggested data-only tweaks",
    ):
        assert section_heading in text, f"missing report section: {section_heading!r}"
    # Determinism re-check is the auditor's own correctness gate. If a
    # change introduces nondeterminism, the auditor itself flags it before
    # anything else can hide the regression.
    assert result["determinism_passed"], (
        f"auditor determinism re-check failed: {result['determinism_mismatches']}"
    )
    assert "not impossible" in text
    assert "not a survival estimate" in text
    assert "realism" in text
    assert result["ribbon_evaluated"] + result["ribbon_skipped_alive"] == 1
    assert len(result["rows"]) == 1
    assert result["rows"][0]["strategy"] == "balanced"


@pytest.mark.integration
def test_cause_bucket_classification() -> None:
    # Pin the mapping from cause-of-death strings to balance buckets so a
    # future engine cause-string change doesn't silently re-shape the report.
    assert _classify_cause("accident") == "accident"
    assert _classify_cause("cardiac") == "chronic_disease"
    assert _classify_cause("cancer") == "chronic_disease"
    assert _classify_cause("stroke") == "chronic_disease"
    assert _classify_cause("chronic") == "chronic_disease"
    assert _classify_cause("old_age") == "old_age"
    assert _classify_cause("cognitive_decline") == "old_age"
    assert _classify_cause("alive_at_horizon") == "alive_at_horizon"
    # Unknown cause -> "other" so the percentages don't silently distort.
    assert _classify_cause("zombie_apocalypse") == "other"


@pytest.mark.integration
def test_bucketize_causes_counts() -> None:
    rows = [
        {"cause_of_death": "accident"},
        {"cause_of_death": "accident"},
        {"cause_of_death": "cardiac"},
        {"cause_of_death": "old_age"},
        {"cause_of_death": "alive_at_horizon"},
    ]
    buckets = _bucketize_causes(rows)
    assert buckets["accident"] == 2
    assert buckets["chronic_disease"] == 1
    assert buckets["old_age"] == 1
    assert buckets["alive_at_horizon"] == 1


@pytest.mark.integration
def test_solved_strategy_detector_threshold() -> None:
    # Construct synthetic means where strategy "A" beats every other on every
    # signal by more than 20% — the detector must flag it.
    per_strategy = {
        "A": {"lifespan": 90.0, "career_events_count": 90.0, "relationship_count": 90.0},
        "B": {"lifespan": 60.0, "career_events_count": 60.0, "relationship_count": 60.0},
        "C": {"lifespan": 60.0, "career_events_count": 60.0, "relationship_count": 60.0},
    }
    flagged = _detect_solved_strategy(per_strategy)
    assert len(flagged) == 1
    assert flagged[0]["strategy"] == "A"

    # And a balanced cohort must produce zero flags (no strategy >20% above mean on all signals).
    balanced = {
        "A": {"lifespan": 70.0, "career_events_count": 50.0, "relationship_count": 40.0},
        "B": {"lifespan": 72.0, "career_events_count": 48.0, "relationship_count": 42.0},
        "C": {"lifespan": 68.0, "career_events_count": 52.0, "relationship_count": 38.0},
    }
    assert _detect_solved_strategy(balanced) == []


def test_ribbon_evaluation_failure_is_not_rarity(monkeypatch):
    from types import SimpleNamespace
    from aetherweave.agents.legacy import LegacyAgent
    catalog = LegacyAgent().catalog
    world = SimpleNamespace(protagonist=lambda: SimpleNamespace(death_year=2080))

    def broken_evaluator(*args, **kwargs):
        raise ValueError("synthetic evaluation failure")

    monkeypatch.setattr(LegacyAgent, "evaluate", broken_evaluator)
    row = {"strategy": "balanced", "seed": 42, "life_idx": 1}
    with pytest.raises(RuntimeError, match="distribution is not qualified") as error:
        _evaluate_ribbon_distribution([(row, world, 90.0)], catalog)
    assert isinstance(error.value.__cause__, ValueError)
    assert "seed=42" in str(error.value)


def test_ribbon_witness_and_skipped_alive_are_distinct(monkeypatch):
    from types import SimpleNamespace
    from aetherweave.agents.legacy import LegacyAgent

    catalog = LegacyAgent().catalog
    award = catalog[0]
    monkeypatch.setattr(LegacyAgent, "evaluate", lambda *a, **k: [award])
    dead = SimpleNamespace(protagonist=lambda: SimpleNamespace(death_year=2080))
    alive = SimpleNamespace(protagonist=lambda: SimpleNamespace(death_year=None))
    row = {"strategy": "balanced", "seed": 42, "life_idx": 1}
    counts, absent, witnesses, evaluated, skipped = _evaluate_ribbon_distribution(
        [(row, dead, 90.0), (row, alive, 90.0)], catalog
    )
    assert (evaluated, skipped) == (1, 1)
    assert counts[award.id] == 1
    assert award not in absent
    assert len(absent) == len(catalog) - 1
    assert witnesses == {award.id: {**row, "death_year": 2080}}


@pytest.mark.parametrize("lives_per,years", [(0, 30), (1, 0), (-1, 30)])
def test_empty_audit_cannot_report_a_pass(tmp_path, lives_per, years):
    with pytest.raises(ValueError, match="positive integer"):
        run_audit(lives_per=lives_per, years=years, report_dir=tmp_path)

def test_iron_constitution_predicate_witness_and_boundary():
    """Construct a valid finished state, not a claim of simulated reachability."""
    from aetherweave.agents.legacy import LegacyAgent
    from aetherweave.models import Character, WorldState, TraitVector

    protagonist = Character(
        id="fixture", name="Fixture", birth_year=1900, death_year=1975,
        traits=TraitVector(), is_protagonist=True,
    )
    world = WorldState(
        seed=42, current_year=1975, protagonist_id=protagonist.id,
        characters={protagonist.id: protagonist},
    )
    row = {"strategy": "directed-fixture", "seed": 42, "life_idx": 0}
    catalog = LegacyAgent().catalog
    counts, absent, witnesses, evaluated, skipped = _evaluate_ribbon_distribution(
        [(row, world, 90.0)], catalog
    )
    assert counts["iron_constitution"] == 1
    assert witnesses["iron_constitution"]["death_year"] == 1975
    assert all(r.id != "iron_constitution" for r in absent)
    assert (evaluated, skipped) == (1, 0)
    below, absent, witnesses, _, _ = _evaluate_ribbon_distribution(
        [(row, world, 89.99)], catalog
    )
    assert below["iron_constitution"] == 0
    assert "iron_constitution" not in witnesses
    assert any(r.id == "iron_constitution" for r in absent)
