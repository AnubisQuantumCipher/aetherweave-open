"""Tests for the lifestyle_extreme pattern catalog.

Pins the surface: catalog imports cleanly, has enough entries, matches
the headline phrases, mutates the right fields (military_service,
lifestyle_path, body_mods, notoriety), and stays severity-banded.
"""
from __future__ import annotations

import re

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
)
from aetherweave.simulation.classifier_patterns import lifestyle_extreme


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
    """Walk the catalog the way the engine would and return the
    builder's ClassifiedAction (or None)."""
    ws = _solo()
    for pattern, builder in lifestyle_extreme.PATTERNS:
        if pattern.search(text):
            return builder(text, ws), ws
    return None, ws


# ----- 1. module loads, catalog populated -----------------------------------


def test_module_imports_and_patterns_non_empty() -> None:
    assert hasattr(lifestyle_extreme, "PATTERNS")
    assert isinstance(lifestyle_extreme.PATTERNS, tuple)
    assert len(lifestyle_extreme.PATTERNS) > 0
    for entry in lifestyle_extreme.PATTERNS:
        assert isinstance(entry, tuple) and len(entry) == 2
        regex, builder = entry
        assert isinstance(regex, re.Pattern)
        assert callable(builder)


# ----- 2. catalog has roughly the target count ------------------------------


def test_patterns_close_to_target_count() -> None:
    target = 20
    assert len(lifestyle_extreme.PATTERNS) >= int(target * 0.7)


# ----- 3a. specific match: navy seal sets military_service + lifestyle ------


def test_navy_seal_sets_military_and_lifestyle() -> None:
    classified, ws = _first_match("I become a Navy SEAL after BUDs training")
    assert classified is not None
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert prot.military_service == "us_navy_seal"
    assert prot.lifestyle_path == "elite_military"
    assert "elite" in classified.tags
    assert classified.karma_delta >= 0


# ----- 3b. specific match: monk takes vow of poverty zeroing savings --------


def test_monk_takes_vow_of_poverty() -> None:
    ws = _solo(seed=42)
    ws.protagonist().finances.liquid_savings = 250_000.0
    matched = False
    for pattern, builder in lifestyle_extreme.PATTERNS:
        if pattern.search("I become a Buddhist monk"):
            classified = builder("I become a Buddhist monk", ws)
            classified.apply_mutations(ws)
            matched = True
            assert classified.karma_delta >= 5.0
            assert classified.karma_delta <= 10.0
            assert ws.protagonist().lifestyle_path == "monastic"
            assert ws.protagonist().finances.liquid_savings == 0.0
            break
    assert matched, "monk pattern should match the phrase"


# ----- 4. biker gang touches notoriety (a NEW Character field) --------------


def test_biker_gang_bumps_notoriety_and_body_mod() -> None:
    classified, ws = _first_match("Join a biker gang and get my colors at the rally")
    assert classified is not None
    before = ws.protagonist().notoriety
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert prot.notoriety > before
    assert "club_tattoo" in prot.body_mods
    assert prot.lifestyle_path == "outlaw_biker"


# ----- 5. severity banding stays within moderate / major --------------------


def test_severity_in_expected_band() -> None:
    allowed = {SEVERITY_MODERATE, SEVERITY_MAJOR}
    ws = _solo(seed=99)
    sampled = 0
    for pattern, builder in lifestyle_extreme.PATTERNS:
        # Generate a representative phrase from the regex by using one
        # of its literal alternatives. Walk the catalog with a tame
        # placeholder text and let the builder run with the world.
        classified = builder("placeholder authored text", ws)
        assert classified.severity in allowed, (
            f"unexpected severity {classified.severity} for builder {builder.__name__}"
        )
        assert -5.0 <= classified.karma_delta <= 10.0
        assert 0 <= classified.ripple_horizon <= 12
        sampled += 1
    assert sampled == len(lifestyle_extreme.PATTERNS)


# ----- 6. negative: catalog is not trigger-happy on unrelated text ----------


def test_unrelated_text_does_not_match_catalog() -> None:
    # Nothing in these phrases overlaps the lifestyle-extreme vocabulary.
    negatives = [
        "I eat a sandwich and watch the news",
        "Filed my quarterly taxes on time",
        "Took the dog for a walk in the park",
        "Drove to the grocery store for milk",
    ]
    for phrase in negatives:
        for pattern, _builder in lifestyle_extreme.PATTERNS:
            assert pattern.search(phrase) is None, (
                f"pattern {pattern.pattern!r} unexpectedly matched: {phrase!r}"
            )


# ----- bonus: world refugee marks displacement + clears savings -------------


def test_war_refugee_clears_savings_and_relocates() -> None:
    ws = _solo(seed=77)
    ws.protagonist().finances.liquid_savings = 50_000.0
    matched = False
    for pattern, builder in lifestyle_extreme.PATTERNS:
        if pattern.search("become a war refugee"):
            classified = builder("become a war refugee", ws)
            classified.apply_mutations(ws)
            matched = True
            prot = ws.protagonist()
            assert prot.lifestyle_path == "refugee"
            assert prot.location_id == "refugee_camp"
            assert prot.finances.liquid_savings == 0.0
            assert "displaced" in prot.coping_traits
            break
    assert matched
