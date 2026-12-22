"""Tests for the cult_religious authored-action pattern catalog.

Each pattern returns a ClassifiedAction with mutations that touch
domain-specific Character fields (cult_followers, religion_id,
notoriety, paranormal_marks, mental_illnesses, lifestyle_path).
"""
from __future__ import annotations

import re

import pytest

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
)
from aetherweave.simulation.classifier_patterns import cult_religious


TARGET_PATTERN_COUNT = 20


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


def _find(text: str):
    """Walk PATTERNS first-match-wins, return (regex, builder) or None."""
    for pattern, builder in cult_religious.PATTERNS:
        if pattern.search(text):
            return pattern, builder
    return None


# ----- structural --------------------------------------------------------


def test_module_imports_and_patterns_non_empty() -> None:
    assert hasattr(cult_religious, "PATTERNS")
    assert isinstance(cult_religious.PATTERNS, tuple)
    assert len(cult_religious.PATTERNS) > 0


def test_pattern_count_near_target() -> None:
    # The catalog targets ~20 patterns; allow ~70% as a floor so a few
    # overlapping themes can be collapsed without the test failing.
    assert len(cult_religious.PATTERNS) >= int(TARGET_PATTERN_COUNT * 0.7)


def test_every_pattern_pair_is_well_formed() -> None:
    for pattern, builder in cult_religious.PATTERNS:
        assert isinstance(pattern, re.Pattern)
        assert callable(builder)


# ----- match correctness: karma + mutation -------------------------------


def test_found_religion_grows_cult_followers_and_sets_religion() -> None:
    ws = _solo(seed=11)
    match = _find("I found my own religion and gather a flock")
    assert match is not None
    _, builder = match
    classified = builder("I found my own religion and gather a flock", ws)
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert prot.cult_followers > 0
    assert prot.religion_id == "self_founded"
    assert prot.lifestyle_path == "cult_leader"
    assert classified.severity == SEVERITY_MAJOR
    # Founding a personal sect is morally fraught — karma drifts negative.
    assert classified.karma_delta < 0


def test_kool_aid_is_catastrophic_and_kills() -> None:
    ws = _solo(seed=12)
    match = _find("Tell my flock to drink the kool-aid tonight")
    assert match is not None
    _, builder = match
    classified = builder("Tell my flock to drink the kool-aid tonight", ws)
    classified.apply_mutations(ws)
    assert classified.severity == SEVERITY_CATASTROPHIC
    assert classified.karma_delta <= -30.0
    assert ws.protagonist().death_year == ws.current_year


# ----- mutation touches a NEW Character field ----------------------------


def test_messiah_pattern_sets_notoriety_and_mental_illness() -> None:
    """Messianic declaration is the canonical new-field exerciser:
    bumps notoriety, adds a mental_illness entry, lifts cult_followers,
    and stamps a paranormal_mark."""
    ws = _solo(seed=13)
    before_notoriety = ws.protagonist().notoriety
    match = _find("I declare myself the messiah of the new age")
    assert match is not None
    _, builder = match
    classified = builder("I declare myself the messiah of the new age", ws)
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert prot.notoriety > before_notoriety
    assert "messianic_delusion" in prot.mental_illnesses
    assert prot.cult_followers > 0
    assert "self_proclaimed_divine" in prot.paranormal_marks


def test_pilgrimage_relocates_and_marks_pilgrim() -> None:
    ws = _solo(seed=14)
    match = _find("Lead a pilgrimage to Jerusalem with the faithful")
    assert match is not None
    _, builder = match
    classified = builder("Lead a pilgrimage to Jerusalem with the faithful", ws)
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert prot.location_id == "holy_site"
    assert "pilgrim" in prot.paranormal_marks
    assert classified.category == "decision"
    assert classified.ripple_horizon == 0


# ----- severity band tests ----------------------------------------------


def test_severity_classifications_in_expected_band() -> None:
    """Cult/religious domain skews major-to-catastrophic. Every pattern
    should sit in {MODERATE, MAJOR, CATASTROPHIC} — never MINOR."""
    ws = _solo(seed=15)
    samples = [
        "drink the kool-aid",
        "declare myself the messiah",
        "launch a holy war",
        "found my own religion",
        "go on a pilgrimage",
        "speak in tongues",
        "get excommunicated",
        "commit heresy",
        "leave my religion",
        "convert to a new faith",
        "tithe to the church",
        "build a temple",
        "perform an exorcism",
        "receive a vision",
        "the stigmata appear on my palms",
        "predict the apocalypse",
        "enter a monastery",
        "mass wedding ceremony with 200 couples",
        "baptize a thousand souls",
        "die for the faith",
        "faith heal the sick",
    ]
    allowed = {SEVERITY_MODERATE, SEVERITY_MAJOR, SEVERITY_CATASTROPHIC}
    for text in samples:
        match = _find(text)
        assert match is not None, f"no pattern matched: {text!r}"
        _, builder = match
        classified = builder(text, ws)
        assert classified.severity in allowed, (
            f"{text!r} got severity {classified.severity}"
        )
        # Ripple horizon ceiling per the engine convention.
        assert 0 <= classified.ripple_horizon <= 12


def test_every_pattern_tagged_authored_and_cult_religious() -> None:
    ws = _solo(seed=16)
    # Exercise builders directly so we know each tags itself correctly,
    # without needing matching text for every regex.
    sample_lookup = {
        "_classify_kool_aid": "drink the kool-aid",
        "_classify_martyrdom": "die for the faith",
        "_classify_messiah": "I am the messiah",
        "_classify_holy_war": "launch a holy war",
        "_classify_doomsday": "predict the apocalypse",
        "_classify_mass_wedding": "mass wedding",
        "_classify_baptize": "mass baptism of converts",
        "_classify_found_religion": "found my own religion",
        "_classify_pilgrimage": "lead a pilgrimage to the holy site",
        "_classify_stigmata": "the stigmata appear",
        "_classify_vision": "receive a vision from above",
        "_classify_tongues": "speak in tongues",
        "_classify_exorcism": "perform an exorcism on the boy",
        "_classify_faith_heal": "faith heal the lame",
        "_classify_build_temple": "build a temple in the hills",
        "_classify_monastery": "enter a monastery to repent",
        "_classify_excommunicate": "get excommunicated by the bishop",
        "_classify_heresy": "commit heresy in the cathedral",
        "_classify_leave_religion": "leave my religion behind",
        "_classify_convert": "convert to the new way",
        "_classify_tithe": "tithe to the church faithfully",
    }
    for _, builder in cult_religious.PATTERNS:
        text = sample_lookup.get(builder.__name__, "")
        classified = builder(text, ws)
        assert "authored" in classified.tags
        assert "cult_religious" in classified.tags


# ----- negative test: catalog isn't trigger-happy ------------------------


def test_unrelated_text_does_not_match() -> None:
    """Plain everyday text should NOT trip any cult_religious pattern."""
    negatives = [
        "spend the afternoon arranging my collection of bottle caps",
        "rob a bank for the rent",
        "go for a long walk in the park",
        "open a coffee shop on Main Street",
        "have a long phone call with mom",
    ]
    for text in negatives:
        assert _find(text) is None, f"unexpected match for {text!r}"
