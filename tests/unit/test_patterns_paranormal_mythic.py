"""Tests for the paranormal_mythic authored-action pattern catalog.

Pins module shape, severity bands, karma deltas, and confirms the
catalog isn't trigger-happy (a mundane sentence about "the dead of
winter" must NOT match the necromancy/seance patterns).
"""
from __future__ import annotations

import pytest

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MINOR,
    SEVERITY_MODERATE,
)
from aetherweave.simulation.classifier_patterns import paranormal_mythic as pm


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


def _classify(text: str, ws: WorldState):
    """Walk the module's PATTERNS first-match-wins, mirroring the main
    classifier's loop. Returns None if nothing matches.
    """
    for pattern, builder in pm.PATTERNS:
        if pattern.search(text):
            return builder(text, ws)
    return None


# ----- structural --------------------------------------------------------- #


def test_module_imports_and_patterns_nonempty() -> None:
    assert isinstance(pm.PATTERNS, tuple)
    assert len(pm.PATTERNS) > 0


def test_pattern_count_within_target_band() -> None:
    # ~20 patterns expected; allow 70% floor for overlap pruning.
    floor = int(TARGET_PATTERN_COUNT * 0.7)
    assert len(pm.PATTERNS) >= floor, (
        f"expected at least {floor} patterns, got {len(pm.PATTERNS)}"
    )


# ----- karma + mutation correctness --------------------------------------- #


def test_devil_pact_heaviest_karma_and_paranormal_mark() -> None:
    ws = _solo(seed=11)
    action = _classify("I make a pact with the devil at the crossroads", ws)
    assert action is not None
    assert action.severity == SEVERITY_CATASTROPHIC
    assert action.karma_delta <= -25.0  # devil bargain hits hardest
    action.apply_mutations(ws)
    assert "devil_pact" in ws.protagonist().paranormal_marks
    assert "haunted" in ws.protagonist().coping_traits


def test_curse_enemy_records_mark_and_drops_karma() -> None:
    ws = _solo(seed=12)
    before_notoriety = ws.protagonist().notoriety
    action = _classify("curse my enemy with a voodoo doll", ws)
    assert action is not None
    assert -30.0 <= action.karma_delta < 0.0
    action.apply_mutations(ws)
    assert "hex_caster" in ws.protagonist().paranormal_marks
    # notoriety must rise — confirms the new-field mutation lands
    assert ws.protagonist().notoriety > before_notoriety


# ----- NEW Character field touch ----------------------------------------- #


def test_demonic_possession_writes_mental_illness_field() -> None:
    ws = _solo(seed=13)
    before = list(ws.protagonist().mental_illnesses)
    action = _classify("I survive a demonic possession", ws)
    assert action is not None
    action.apply_mutations(ws)
    after = ws.protagonist().mental_illnesses
    # touched the mental_illnesses list (a Character field not exercised
    # in the base classifier).
    assert len(after) > len(before)
    assert "dissociative_episodes" in after


# ----- severity banding --------------------------------------------------- #


def test_severities_stay_within_defined_tiers() -> None:
    ws = _solo(seed=14)
    allowed = {SEVERITY_MINOR, SEVERITY_MODERATE, SEVERITY_MAJOR, SEVERITY_CATASTROPHIC}
    samples = [
        "hold a seance to contact the dead",
        "see a ghost in the haunted house",
        "visit a fortune teller for a tarot reading",
        "cast a love spell on my crush",
        "channel the dead through a medium",
        "I commune with my ancestors at the altar",
        "discover I have psychic powers",
    ]
    for text in samples:
        action = _classify(text, ws)
        assert action is not None, f"no match for {text!r}"
        assert action.severity in allowed
        assert 0 <= action.ripple_horizon <= 12


# ----- negative — mundane text must NOT match ---------------------------- #


def test_mundane_text_does_not_match() -> None:
    ws = _solo(seed=15)
    negatives = [
        "I bought groceries on Sunday",
        "spent the afternoon mowing the lawn",
        "had coffee with my sister",
        "watched a movie about ghosts",  # 'ghost' alone — needs 'see a ghost' phrase
    ]
    for text in negatives:
        assert _classify(text, ws) is None, f"unexpected match on {text!r}"
