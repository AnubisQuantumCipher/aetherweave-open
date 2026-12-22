"""Tests for the identity_body authored-action pattern catalog.

Pins module shape, pattern count, a handful of specific match cases,
mutation correctness on the new Character fields (body_mods,
gender_identity, lifestyle_path), severity bands, and at least one
negative case so the catalog isn't trigger-happy.
"""
from __future__ import annotations

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_MAJOR,
    SEVERITY_MINOR,
    SEVERITY_MODERATE,
)
from aetherweave.simulation.classifier_patterns import identity_body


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


def _classify_local(text: str, world: WorldState):
    """Walk the identity_body PATTERNS table first-match-wins.

    Returns None when no pattern matches (mirrors how the main
    classifier handles long-tail text before falling through to the
    catch-all).
    """
    for pattern, builder in identity_body.PATTERNS:
        if pattern.search(text):
            return builder(text, world)
    return None


# ----- module + catalog shape --------------------------------------------


def test_module_imports_and_patterns_non_empty() -> None:
    assert hasattr(identity_body, "PATTERNS")
    assert isinstance(identity_body.PATTERNS, tuple)
    assert len(identity_body.PATTERNS) > 0


def test_pattern_count_meets_target() -> None:
    # Target was ~20; 0.7 floor = 14.
    assert len(identity_body.PATTERNS) >= 14


# ----- specific match cases ---------------------------------------------


def test_full_sleeve_tattoo_adds_body_mod_and_spends_money() -> None:
    ws = _solo(seed=2)
    ws.protagonist().finances.liquid_savings = 10_000.0
    before = ws.protagonist().finances.liquid_savings
    classified = _classify_local("get a full sleeve tattoo for my 30th", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    assert "full_sleeve_tattoo" in ws.protagonist().body_mods
    assert classified.karma_delta == 0.0
    assert ws.protagonist().finances.liquid_savings < before


def test_come_out_as_trans_sets_gender_identity() -> None:
    ws = _solo(seed=3)
    classified = _classify_local("I come out as trans this year", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    assert ws.protagonist().gender_identity == "trans"
    assert classified.karma_delta == 0.0
    assert "transitioning" in ws.protagonist().coping_traits


# ----- mutation touches NEW Character field -----------------------------


def test_go_goth_sets_lifestyle_path() -> None:
    ws = _solo(seed=4)
    classified = _classify_local("go goth for the summer", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    assert ws.protagonist().lifestyle_path == "goth"


def test_gender_confirmation_surgery_records_body_mod() -> None:
    ws = _solo(seed=5)
    ws.protagonist().finances.liquid_savings = 100_000.0
    classified = _classify_local("get gender confirmation surgery", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    assert "gender_affirming_surgery" in ws.protagonist().body_mods


# ----- severity classifications inside expected band --------------------


def test_severity_bands_within_domain() -> None:
    ws = _solo(seed=6)
    permitted = {SEVERITY_MINOR, SEVERITY_MODERATE, SEVERITY_MAJOR}
    # Walk through a representative spread of phrasings.
    samples = [
        "get a full sleeve tattoo",
        "shave my head",
        "dye my hair pink",
        "pierce my septum",
        "come out as trans",
        "get a nose job",
        "get face tattoos",
        "gain 60 pounds",
        "lose 50 pounds",
        "change my name legally",
    ]
    for s in samples:
        classified = _classify_local(s, ws)
        assert classified is not None, f"expected match for {s!r}"
        assert classified.severity in permitted, (
            f"severity {classified.severity} out of band for {s!r}"
        )


def test_face_tattoo_is_major_other_piercings_minor() -> None:
    ws = _solo(seed=7)
    face = _classify_local("get face tattoos done in one sitting", ws)
    septum = _classify_local("pierce my septum at the studio", ws)
    assert face is not None and septum is not None
    assert face.severity == SEVERITY_MAJOR
    assert septum.severity == SEVERITY_MINOR


# ----- negative test: not trigger-happy ---------------------------------


def test_unrelated_text_does_not_match() -> None:
    ws = _solo(seed=8)
    # Pure career / non-identity phrase -- must not match anything here.
    assert _classify_local("file my tax return", ws) is None
    assert _classify_local("read a book about birds", ws) is None
    # Mentions hair as decor but not as a self-action.
    assert _classify_local("the curtains match my hair", ws) is None
