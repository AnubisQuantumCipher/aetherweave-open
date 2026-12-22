"""Tests for the mafia / organised-crime authored-action pattern catalog.

The PATTERNS tuple is consumed by the main action classifier first-match-
wins. These tests pin the catalog shape, the karma physics, and the
mutation effects so future churn doesn't silently break the lane.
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
from aetherweave.simulation.classifier_patterns import mafia_organised as M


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


def _classify(text: str, world: WorldState):
    """First-match-wins walker mirroring the main classifier's loop."""
    for pattern, builder in M.PATTERNS:
        if pattern.search(text):
            return builder(text, world)
    return None


# ----- shape -------------------------------------------------------------- #


def test_module_imports_and_patterns_nonempty() -> None:
    assert isinstance(M.PATTERNS, tuple)
    assert len(M.PATTERNS) > 0
    # Every entry must be (compiled regex, callable).
    for regex, builder in M.PATTERNS:
        assert isinstance(regex, re.Pattern)
        assert callable(builder)


def test_patterns_hit_target_count() -> None:
    # Allow ~30% flex since some idioms collapse into one canonical regex.
    assert len(M.PATTERNS) >= int(TARGET_PATTERN_COUNT * 0.7)


# ----- specific match cases ---------------------------------------------- #


def test_become_boss_sets_rank_and_drops_karma() -> None:
    ws = _solo(seed=11)
    classified = _classify("I take over the family and become the boss", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert prot.mafia_rank == "boss"
    assert prot.lifestyle_path == "organized_crime"
    # Climbing the throne is amoral — net negative karma.
    assert classified.karma_delta < 0
    # And lucrative.
    assert prot.finances.liquid_savings >= 500_000.0


def test_whack_rival_records_crime_and_tanks_karma() -> None:
    ws = _solo(seed=12)
    classified = _classify("whack a rival capo at the steakhouse", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    # Karma deltas in this domain skew major-negative for blood.
    assert classified.karma_delta <= -25.0
    assert classified.severity == SEVERITY_CATASTROPHIC
    assert prot.criminal_history, "expected a murder-for-hire crime record"
    assert prot.criminal_history[0].kind == "murder_for_hire"
    assert "haunted" in prot.coping_traits


# ----- touch a NEW Character field (notoriety + mafia_rank) -------------- #


def test_made_man_touches_new_character_fields() -> None:
    ws = _solo(seed=13)
    prot_before = ws.protagonist()
    assert prot_before.mafia_rank is None
    assert prot_before.notoriety == 0.0

    classified = _classify("become a made man at the social club", ws)
    assert classified is not None
    classified.apply_mutations(ws)

    prot = ws.protagonist()
    # mafia_rank is the new field this pattern exercises.
    assert prot.mafia_rank == "made_man"
    # Notoriety bumped into the positive band — within [-1, 1] clamp.
    assert prot.notoriety > 0.0
    assert -1.0 <= prot.notoriety <= 1.0


def test_witness_protection_severs_rank_and_dumps_notoriety() -> None:
    ws = _solo(seed=14)
    # Pre-seed the protagonist as a made man so witsec actually severs.
    ws.protagonist().mafia_rank = "capo"
    ws.protagonist().notoriety = 0.5

    classified = _classify("enter witness protection after the trial", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    # mafia_rank reset to None and lifestyle switched.
    assert prot.mafia_rank is None
    assert prot.lifestyle_path == "witness_protection"
    # Notoriety dropped (bump was -0.5, clamped to [-1, 1]).
    assert prot.notoriety < 0.5
    # Karma is net-positive — choosing the law over the oath.
    assert classified.karma_delta > 0


# ----- severity band ------------------------------------------------------ #


def test_severity_bands_match_domain_expectations() -> None:
    ws = _solo(seed=15)
    # Catastrophic tier — boss promotion is irreversible.
    boss = _classify("become boss of the family", ws)
    assert boss is not None and boss.severity == SEVERITY_CATASTROPHIC

    # Major tier — protection racket / rise to capo / become made man.
    racket = _classify("run a protection racket on the avenue", ws)
    assert racket is not None and racket.severity == SEVERITY_MAJOR

    # Moderate tier — fencing goods and Sunday dinners.
    dinner = _classify("Sunday gravy with the family at the club", ws)
    assert dinner is not None and dinner.severity == SEVERITY_MODERATE

    # The catalog should be predominantly major+. Sample the catalog.
    sample_severities = {SEVERITY_MAJOR, SEVERITY_CATASTROPHIC}
    bigs = 0
    for _, builder in M.PATTERNS:
        ws2 = _solo(seed=99)
        out = builder("test", ws2)
        if out.severity in sample_severities:
            bigs += 1
    # At least 70% of patterns should be major or catastrophic.
    assert bigs / len(M.PATTERNS) >= 0.7


def test_karma_deltas_stay_in_documented_band() -> None:
    # Spec says karma deltas range -30..+5 in this domain.
    for _, builder in M.PATTERNS:
        ws = _solo(seed=42)
        out = builder("test", ws)
        assert -30.0 <= out.karma_delta <= 5.0, (
            f"karma_delta {out.karma_delta} out of band for {out.title}"
        )


def test_ripple_horizon_within_limits() -> None:
    for _, builder in M.PATTERNS:
        ws = _solo(seed=42)
        out = builder("test", ws)
        assert 0 <= out.ripple_horizon <= 12


# ----- negative / non-match guard ---------------------------------------- #


def test_unrelated_text_does_not_match_catalog() -> None:
    ws = _solo(seed=16)
    # Mundane, non-mafia phrasing. The catalog must NOT match.
    assert _classify("watered the petunias on the back porch", ws) is None
    assert _classify("read a book about the renaissance", ws) is None
    assert _classify("painted the bedroom blue", ws) is None


def test_tags_carry_domain_marker() -> None:
    # Every authored mafia action must be tagged so the curator can route
    # it as organised-crime content.
    for _, builder in M.PATTERNS:
        ws = _solo(seed=42)
        out = builder("test", ws)
        assert "authored" in out.tags
        assert "mafia_organised" in out.tags
