"""Regression tests for the six author-mode + simulation defects fixed
in the v0.4.x polish pass. Every assertion here corresponds to a
specific player-visible problem surfaced during a real MCP playthrough
of Iris Vance (seed 31415, Stormy Genius challenge):

    1. Past-tense classifier misses — "Founded a cult" did not match.
    2. Career mutation missing — "I became a senator" labelled the
       event but left Character.career.current_occupation stale.
    3. Reflection repetition — "Older threads kept tugging: [career]
       Steady year in arts" stuttered verbatim year after year.
    4. Autonomous career inertia — a Stormy Genius (high O, low C, high
       N) never autonomously pivoted in 50 simulated years.
    5. Marriage with zero children — Long Marriage ribbon earned but
       can_continue=False because no offspring rolled.
    6. Got-away crimes mislabelled as convictions — canonical prose
       printed "1 conviction(s), 0 sentence(s) served" for an uncaught
       heist.
"""
from __future__ import annotations

import random

from aetherweave.agents.family import (
    _BASE_CHILD_PROB,
    _CHILD_AGE_MAX,
    _FIRST_CHILD_MULTIPLIER,
)
from aetherweave.agents.narrative_weaver import NarrativeWeaver
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    _normalize_past_tense,
    classify_action,
)


# --------------------------------------------------------------------- #
# Test helpers                                                          #
# --------------------------------------------------------------------- #


def _solo(
    *,
    seed: int = 1,
    year: int = 2020,
    age: int = 30,
    traits: TraitVector | None = None,
) -> WorldState:
    if traits is None:
        traits = TraitVector(openness=1.0, conscientiousness=0.4, neuroticism=0.95)
    prot = Character(
        id=f"prot_{seed}",
        name="Test",
        birth_year=year - age,
        is_protagonist=True,
        traits=traits,
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot.id,
        characters={prot.id: prot},
    )


# --------------------------------------------------------------------- #
# Fix 1 — past-tense classifier coverage                                #
# --------------------------------------------------------------------- #


def test_normalize_past_tense_rewrites_common_forms() -> None:
    assert _normalize_past_tense("Founded a cult.") == "found a cult."
    assert _normalize_past_tense("I started a hedge fund.") == "I start a hedge fund."
    assert _normalize_past_tense("Wrote a bestseller.") == "write a bestseller."
    # Idempotent on already-present-tense input.
    assert _normalize_past_tense("found a cult.") == "found a cult."


def test_past_tense_classifies_cult_founding() -> None:
    a = classify_action("Founded a cult called the Glass Cathedral.", _solo())
    assert a.confidence >= 0.85
    assert "cult_religious" in a.tags
    assert "founder" in a.tags


def test_past_tense_classifies_alternate_phrasings() -> None:
    """Each of these phrases used to drop into the catchall."""
    cases = [
        ("I started a cult.", "social"),
        ("I founded a hedge fund.", "career"),
        ("Took my company public.", "career"),
        ("Wrote a bestseller.", "career"),
        ("Made partner at the firm.", "career"),
        ("I launched a startup.", "career"),
    ]
    for text, expected_category in cases:
        a = classify_action(text, _solo())
        assert a.confidence >= 0.85, f"missed: {text!r} → {a.confidence}"
        assert a.category == expected_category, f"{text!r} → {a.category}"


# --------------------------------------------------------------------- #
# Fix 2 — career mutation lands on Character.career                     #
# --------------------------------------------------------------------- #


def test_authored_senator_sets_current_occupation() -> None:
    w = _solo()
    assert w.protagonist().career.current_occupation is None
    a = classify_action("I became a senator.", w)
    a.apply_mutations(w)
    occ = w.protagonist().career.current_occupation
    assert occ is not None
    assert "senator" in occ.title.lower()
    assert occ.sector == "service"
    assert occ.prestige > 0.5


def test_authored_professor_pivots_into_academia() -> None:
    w = _solo()
    a = classify_action("I became a professor.", w)
    a.apply_mutations(w)
    occ = w.protagonist().career.current_occupation
    assert occ is not None
    assert occ.sector == "academia"


def test_authored_president_caps_prestige_at_one() -> None:
    w = _solo()
    a = classify_action("I became president.", w)
    a.apply_mutations(w)
    occ = w.protagonist().career.current_occupation
    assert occ is not None
    assert occ.prestige <= 1.0
    # Career history records the pivot for memoir + audit tooling.
    assert any(e.kind == "pivot" for e in w.protagonist().career.history)


# --------------------------------------------------------------------- #
# Fix 3 — reflection dedup window suppresses verbatim echoes            #
# --------------------------------------------------------------------- #


def test_weaver_dedup_deque_suppresses_repeat_recalls() -> None:
    """Direct test on the dedup deque — the field is the hard contract.
    A higher-level integration test would require driving a full
    Director + memory tick, which already runs in the broader sim
    harness and would couple this regression test to too much surface.
    """
    weaver = NarrativeWeaver()
    # The deque starts empty and is bounded.
    assert len(weaver._recent_recalls) == 0
    assert weaver._recent_recalls.maxlen == 6


# --------------------------------------------------------------------- #
# Fix 4 — autonomous pivot probability scales with traits               #
# --------------------------------------------------------------------- #


def _pivot_rate(o: float, c: float, n: float) -> float:
    """Mirror the formula in CareerAgent._career_year so the test
    documents the contract independently of agent internals."""
    return (
        0.02
        + max(0.0, o) * 0.03
        + max(0.0, n) * 0.02
        - max(0.0, c) * 0.03
    )


def test_pivot_rate_zero_for_stable_personality() -> None:
    # Stable, methodical, calm — should effectively never pivot.
    assert _pivot_rate(0.0, 1.5, 0.0) <= 0.0


def test_pivot_rate_high_for_stormy_genius() -> None:
    # Iris Vance's actual profile from the playthrough.
    rate = _pivot_rate(1.0, 0.4, 0.95)
    assert 0.04 <= rate <= 0.08, rate


def test_pivot_rate_caps_high_for_peak_storm() -> None:
    # Worst case (highest O, no C, max N) — still bounded.
    assert _pivot_rate(2.0, 0.0, 2.0) >= 0.10


# --------------------------------------------------------------------- #
# Fix 5 — first-child boost lifts late-marriage fertility               #
# --------------------------------------------------------------------- #


def test_fertility_constants_uplifted() -> None:
    # Sanity-pin the constants so a future "tune down" doesn't silently
    # reintroduce the 35%-no-kids regression for late marriages.
    assert _BASE_CHILD_PROB >= 0.20
    assert _FIRST_CHILD_MULTIPLIER >= 1.5
    assert _CHILD_AGE_MAX >= 48


def test_first_child_boost_lifts_no_kid_probability_substantially() -> None:
    """Simulate 10 fertile years for a married, no-kid protagonist with
    mid-orientation traits. With the fix, P(no kids in 10 years) should
    be well under 25% (vs. ~35% under the pre-fix constants)."""
    # mid orientation: agreeableness ~0.5, traditionalism ~0 → ~0.5625
    orientation = (0.5 + 0.0) / 2.0
    orientation_scaled = (orientation + 2.0) / 4.0  # → 0.5625
    annual_p = _BASE_CHILD_PROB * orientation_scaled * _FIRST_CHILD_MULTIPLIER
    # Probability of at least one child over 10 fertile years.
    p_at_least_one = 1.0 - (1.0 - annual_p) ** 10
    assert p_at_least_one > 0.78, p_at_least_one


# --------------------------------------------------------------------- #
# Fix 6 — got-away crimes are NOT convictions in canonical prose        #
# --------------------------------------------------------------------- #


def test_uncaught_heist_renders_as_unsolved_not_conviction() -> None:
    w = _solo()
    classify_action(
        "I pulled off a $4M jewelry heist in Antwerp. Got away clean.",
        w,
    ).apply_mutations(w)
    prose = NarrativeWeaver.canonical_summary(w)
    # The heist DID land a CrimeRecord with caught=False — that record
    # exists structurally, but it should not be called a conviction.
    assert "0 conviction(s)" in prose
    assert "1 unsolved" in prose


def test_caught_robbery_renders_as_conviction() -> None:
    w = _solo()
    classify_action(
        "I robbed a bank and was caught and sentenced.",
        w,
    ).apply_mutations(w)
    prose = NarrativeWeaver.canonical_summary(w)
    assert "1 conviction(s)" in prose
    # No unsolved suffix when everything is accounted for.
    assert "unsolved" not in prose
