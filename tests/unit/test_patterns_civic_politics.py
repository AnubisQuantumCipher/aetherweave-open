"""Tests for the civic_politics authored-action pattern catalog.

Pins the regex/builder catalog: import + table shape, two concrete match
cases (electoral fraud + president), a mutation that touches the new
``political_office`` / ``notoriety`` fields, severity band sanity, and
a negative test so the catalog isn't trigger-happy.
"""
from __future__ import annotations

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
)
from aetherweave.simulation.classifier_patterns import civic_politics


# Target pattern count for the domain — tests use *0.7 as a flex floor.
_TARGET = 25


def _solo(seed: int = 1) -> WorldState:
    prot = Character(
        id=f"prot_{seed}",
        name="CivicTest",
        birth_year=1980,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=2024,
        protagonist_id=prot.id,
        characters={prot.id: prot},
    )


def _try_match(text: str, world: WorldState):
    """Walk the civic_politics PATTERNS table and return the first match's
    ClassifiedAction (or None if no pattern fires)."""
    for pattern, builder in civic_politics.PATTERNS:
        if pattern.search(text):
            return builder(text, world)
    return None


# ----- 1. import + table shape -------------------------------------------


def test_module_imports_and_patterns_nonempty() -> None:
    assert hasattr(civic_politics, "PATTERNS")
    assert isinstance(civic_politics.PATTERNS, tuple)
    assert len(civic_politics.PATTERNS) > 0


# ----- 2. catalog depth ---------------------------------------------------


def test_patterns_length_within_target_band() -> None:
    # Flex floor at 70% of target — some patterns may merge.
    assert len(civic_politics.PATTERNS) >= int(_TARGET * 0.7)


# ----- 3a. concrete match: electoral fraud --------------------------------


def test_electoral_fraud_records_crime_and_drops_karma() -> None:
    ws = _solo(seed=11)
    classified = _try_match("commit electoral fraud during the runoff", ws)
    assert classified is not None
    assert classified.karma_delta <= -15.0
    assert classified.severity == SEVERITY_MAJOR
    classified.apply_mutations(ws)
    assert any(c.kind == "electoral_fraud" for c in ws.protagonist().criminal_history)
    assert "civic_politics" in classified.tags


# ----- 3b. concrete match: become president -------------------------------


def test_president_sets_office_and_grants_fame() -> None:
    ws = _solo(seed=12)
    before_fame = ws.protagonist().fame_score
    classified = _try_match("become president after a long campaign", ws)
    assert classified is not None
    assert classified.karma_delta > 0
    classified.apply_mutations(ws)
    assert ws.protagonist().political_office == "president"
    assert ws.protagonist().fame_score > before_fame
    assert ws.protagonist().finances.liquid_savings > 0


# ----- 4. mutation touches NEW Character fields ---------------------------


def test_dictator_sets_office_and_pushes_notoriety() -> None:
    ws = _solo(seed=13)
    before_notoriety = ws.protagonist().notoriety
    classified = _try_match("become a dictator for life and silence the press", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert prot.political_office == "dictator"
    assert prot.notoriety > before_notoriety
    # Catastrophic karma swing on tyranny.
    assert classified.karma_delta <= -25.0


def test_impeachment_clears_political_office() -> None:
    ws = _solo(seed=14)
    ws.protagonist().political_office = "president"
    classified = _try_match("get impeached by the senate", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    assert ws.protagonist().political_office is None


# ----- 5. severity classifications inside expected band -------------------


def test_severity_band_skews_major_to_catastrophic() -> None:
    sample_texts = [
        "become a dictator for life",
        "stage a military coup",
        "lead a revolution against the regime",
        "declare war on a neighboring country",
        "commit electoral fraud",
        "become president",
        "become a senator",
        "sign a peace treaty",
        "get impeached",
    ]
    severities = []
    ws = _solo(seed=15)
    for text in sample_texts:
        classified = _try_match(text, ws)
        assert classified is not None, f"no match for: {text}"
        severities.append(classified.severity)
    # Every match should be at least MODERATE; majority should be MAJOR+.
    assert min(severities) >= SEVERITY_MODERATE
    major_or_above = sum(1 for s in severities if s >= SEVERITY_MAJOR)
    assert major_or_above >= len(sample_texts) * 0.7


def test_ripple_horizon_caps_at_twelve() -> None:
    ws = _solo(seed=16)
    for _, builder in civic_politics.PATTERNS:
        action = builder("dummy", ws)
        assert 0 <= action.ripple_horizon <= 12


# ----- 6. negative test — phrasing that should NOT match ------------------


def test_unrelated_phrasing_does_not_match() -> None:
    ws = _solo(seed=17)
    # "vote" and "election" alone are too generic — we only fire on
    # specific civic verbs. Confirm a generic civic-adjacent line slips
    # past the whole catalog.
    assert _try_match("watched the news after dinner", ws) is None
    assert _try_match("voted in my local election", ws) is None
    assert _try_match("read about the new tax law", ws) is None


def test_exile_is_decision_with_zero_ripple() -> None:
    # Decisions should never ripple per the project convention.
    ws = _solo(seed=18)
    classified = _try_match("flee into exile after the coup", ws)
    assert classified is not None
    # NOTE: "after the coup" contains "coup" — coup pattern fires first.
    # Re-test with a phrasing that hits exile cleanly.
    classified = _try_match("go into exile before dawn", ws)
    assert classified is not None
    assert classified.category == "decision"
    assert classified.ripple_horizon == 0
    classified.apply_mutations(ws)
    assert ws.protagonist().location_id == "exile"
    assert ws.protagonist().political_office is None
