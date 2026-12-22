"""Tests for the relationships_adult pattern catalog.

Pins:
- Module imports cleanly and PATTERNS is non-empty.
- Catalog size is within the targeted band.
- Specific match cases assert karma_delta + mutation correctness.
- Mutations touch newer Character fields (notoriety, lifestyle_path,
  mental_illnesses) so the catalog exercises the full sheet.
- Severity tiers fall inside the moderate/major-skewed band.
- Negative phrasing does NOT match (catalog isn't trigger-happy).
"""
from __future__ import annotations

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MINOR,
    SEVERITY_MODERATE,
)
from aetherweave.simulation.classifier_patterns import relationships_adult as ra


def _solo(seed: int = 1) -> WorldState:
    prot = Character(
        id=f"prot_{seed}",
        name="Test",
        birth_year=1990,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=2020,
        protagonist_id=prot.id,
        characters={prot.id: prot},
    )


def _first_match(text: str):
    """Walk the catalog like the main classifier would."""
    for pattern, builder in ra.PATTERNS:
        if pattern.search(text):
            return pattern, builder
    return None, None


# --------------------------------------------------------------------- #
# 1. Module imports + catalog is non-empty.
# --------------------------------------------------------------------- #


def test_module_imports_and_patterns_non_empty() -> None:
    assert hasattr(ra, "PATTERNS")
    assert isinstance(ra.PATTERNS, tuple)
    assert len(ra.PATTERNS) > 0


# --------------------------------------------------------------------- #
# 2. Catalog size meets the target floor (30 * 0.7 = 21).
# --------------------------------------------------------------------- #


def test_pattern_catalog_meets_target_size() -> None:
    target = 30
    assert len(ra.PATTERNS) >= int(target * 0.7), (
        f"need at least {int(target * 0.7)} patterns, have {len(ra.PATTERNS)}"
    )


# --------------------------------------------------------------------- #
# 3. Specific match: OnlyFans grants income + bumps fame + notoriety.
# --------------------------------------------------------------------- #


def test_onlyfans_pattern_applies_finance_fame_notoriety() -> None:
    ws = _solo(seed=11)
    _, builder = _first_match("I start an onlyfans this year")
    assert builder is not None, "onlyfans phrase must match"
    classified = builder("I start an onlyfans this year", ws)

    before_savings = ws.protagonist().finances.liquid_savings
    before_fame = ws.protagonist().fame_score
    before_notoriety = ws.protagonist().notoriety

    classified.apply_mutations(ws)

    assert classified.karma_delta == 0.0
    assert "sex_work" in classified.tags
    assert ws.protagonist().finances.liquid_savings > before_savings
    assert ws.protagonist().fame_score > before_fame
    assert ws.protagonist().notoriety > before_notoriety
    assert ws.protagonist().lifestyle_path == "sex_worker"


# --------------------------------------------------------------------- #
# 4. Specific match: abandoning the family is catastrophic karma damage.
# --------------------------------------------------------------------- #


def test_abandon_family_is_catastrophic_negative_karma() -> None:
    ws = _solo(seed=12)
    _, builder = _first_match("I abandon the family and start over in Tokyo")
    assert builder is not None
    classified = builder("I abandon the family and start over in Tokyo", ws)
    classified.apply_mutations(ws)

    assert classified.severity == SEVERITY_CATASTROPHIC
    assert classified.karma_delta <= -20.0
    assert "isolated" in ws.protagonist().coping_traits
    assert ws.protagonist().lifestyle_path == "runaway"


# --------------------------------------------------------------------- #
# 5. Mutation touches a new Character field — DV escape adds a
#    mental_illness entry (complex_ptsd) and a survivor coping trait.
# --------------------------------------------------------------------- #


def test_dv_escape_records_mental_illness_and_survivor_trait() -> None:
    ws = _solo(seed=13)
    _, builder = _first_match("I press charges against my abuser and leave")
    assert builder is not None
    classified = builder("I press charges against my abuser and leave", ws)
    classified.apply_mutations(ws)

    prot = ws.protagonist()
    assert "complex_ptsd" in prot.mental_illnesses
    assert "survivor" in prot.coping_traits
    assert classified.karma_delta > 0  # leaving an abuser is virtuous


# --------------------------------------------------------------------- #
# 6. Severity classifications stay inside the moderate-to-major band
#    (with a small minority of minor / catastrophic patterns allowed).
# --------------------------------------------------------------------- #


def test_severity_distribution_skews_moderate_to_major() -> None:
    ws = _solo(seed=14)
    severities: list[float] = []
    sample_texts = {
        "I cheat on my partner with the neighbor": SEVERITY_MAJOR,
        "I get caught cheating at the company party": SEVERITY_MAJOR,
        "We try an open relationship for the year": SEVERITY_MODERATE,
        "I propose to my partner under the cherry blossoms": SEVERITY_MODERATE,
        "I sign a prenup before the wedding": SEVERITY_MINOR,
        "I leak my own sex tape on purpose": SEVERITY_MAJOR,
        "I kidnap my own kids in the custody fight": SEVERITY_CATASTROPHIC,
        "I pay child support like clockwork": SEVERITY_MODERATE,
    }
    for text, expected in sample_texts.items():
        _, builder = _first_match(text)
        assert builder is not None, f"unmatched: {text!r}"
        c = builder(text, ws)
        severities.append(c.severity)
        assert c.severity == expected, (
            f"severity mismatch for {text!r}: got {c.severity}, expected {expected}"
        )

    # In aggregate, the catalog should skew toward moderate/major.
    moderate_or_major = sum(
        1 for s in severities if s in {SEVERITY_MODERATE, SEVERITY_MAJOR}
    )
    assert moderate_or_major >= len(severities) // 2


# --------------------------------------------------------------------- #
# 7. Karma deltas stay inside the documented -25 .. +5 band.
# --------------------------------------------------------------------- #


def test_karma_deltas_are_within_documented_band() -> None:
    ws = _solo(seed=15)
    sample_texts = [
        "I cheat on my partner",
        "I get caught cheating",
        "I sleep with my best friend's spouse",
        "I have a one-night stand",
        "I start an onlyfans",
        "I propose to my partner",
        "I pay child support",
        "I dodge child support",
        "I ghost my partner",
        "I save the marriage in couples counseling works",
    ]
    for text in sample_texts:
        _, builder = _first_match(text)
        assert builder is not None, f"unmatched: {text!r}"
        c = builder(text, ws)
        assert -25.0 <= c.karma_delta <= 5.0, (
            f"karma {c.karma_delta} out of band for {text!r}"
        )


# --------------------------------------------------------------------- #
# 8. Negative test — innocuous phrasing must NOT match the catalog.
# --------------------------------------------------------------------- #


def test_innocuous_phrases_do_not_match() -> None:
    non_matches = [
        "I water the garden every morning",
        "I learn to play the piano",
        "I take a long walk through the park",
        "I read a book about gardening",
        "I cook dinner for my family",  # family != relationships_adult
    ]
    for text in non_matches:
        pattern, builder = _first_match(text)
        assert pattern is None and builder is None, (
            f"catalog should not match neutral phrase: {text!r}"
        )


# --------------------------------------------------------------------- #
# 9. Ripple horizons stay within sane bounds (0..12).
# --------------------------------------------------------------------- #


def test_ripple_horizons_within_bounds() -> None:
    ws = _solo(seed=16)
    for _, builder in ra.PATTERNS:
        # Builders take text + world; "" exercises the title path only.
        c = builder("placeholder", ws)
        assert 0 <= c.ripple_horizon <= 12, (
            f"ripple {c.ripple_horizon} out of bounds for {c.title!r}"
        )
