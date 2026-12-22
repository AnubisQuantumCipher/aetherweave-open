"""Pins for the mental_chronic_health authored-action pattern catalog.

The module exports ``PATTERNS`` — a tuple of ``(regex, builder)`` pairs
the main classifier walks first-match-wins. These tests cover the
contract:
  * the module imports and the table is non-empty,
  * it carries the bulk of the target catalog size,
  * a couple of specific matches produce the expected karma + mutation
    effects (including a Character field that other domains touch),
  * severity tiers stay inside the band the prompt asks for,
  * and unrelated phrasing does NOT match so the catalog isn't
    trigger-happy.
"""
from __future__ import annotations

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MINOR,
    SEVERITY_MODERATE,
)
from aetherweave.simulation.classifier_patterns import mental_chronic_health as mch


_TARGET_PATTERN_COUNT = 25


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


def _first_match(text: str, world: WorldState):
    """Mirror the main classifier's first-match walk over the catalog."""
    for pattern, builder in mch.PATTERNS:
        if pattern.search(text):
            return builder(text, world)
    return None


# ----- 1. Imports + non-empty -------------------------------------------- #


def test_module_imports_and_patterns_table_present() -> None:
    assert hasattr(mch, "PATTERNS")
    assert isinstance(mch.PATTERNS, tuple)
    assert len(mch.PATTERNS) > 0


# ----- 2. Catalog size meets target ------------------------------------- #


def test_pattern_count_meets_threshold() -> None:
    # Some flex per the prompt — 70% of the 25 target is the minimum.
    assert len(mch.PATTERNS) >= int(_TARGET_PATTERN_COUNT * 0.7)


# ----- 3a. Specific match: bipolar diagnosis ---------------------------- #


def test_bipolar_diagnosis_records_illness_and_mood_swing_coping() -> None:
    ws = _solo(seed=11)
    classified = _first_match("diagnosed with bipolar disorder this spring", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    # Karma drift is small for a diagnosis (the body isn't a moral act).
    assert -3.0 <= classified.karma_delta <= 3.0
    assert "bipolar_disorder" in ws.protagonist().mental_illnesses
    assert "mood_cycler" in ws.protagonist().coping_traits
    assert classified.category == "health"
    assert "mental_chronic_health" in classified.tags


# ----- 3b. Specific match: overdose ------------------------------------- #


def test_fentanyl_overdose_is_catastrophic_and_marks_near_death() -> None:
    ws = _solo(seed=12)
    classified = _first_match("overdose on fentanyl in the apartment", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    assert classified.severity == SEVERITY_CATASTROPHIC
    assert classified.karma_delta <= 0.0  # self-harm bias
    assert "near_death" in ws.protagonist().coping_traits
    assert classified.ripple_horizon >= 5


# ----- 4. Mutation touches a NEW Character field ------------------------ #


def test_wheelchair_pattern_adds_body_mod_and_sets_lifestyle_path() -> None:
    ws = _solo(seed=13)
    classified = _first_match("become wheelchair-bound after the accident", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert "wheelchair_user" in prot.body_mods
    # lifestyle_path is one of the named Character fields the prompt
    # called out as available for this domain.
    assert prot.lifestyle_path == "mobility_aided"
    assert "disability" in prot.coping_traits


def test_schizophrenia_lifestyle_path_set_to_medicated() -> None:
    ws = _solo(seed=14)
    classified = _first_match("develop schizophrenia in my late twenties", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    prot = ws.protagonist()
    assert "schizophrenia" in prot.mental_illnesses
    assert prot.lifestyle_path == "medicated"


# ----- 5. Severity stays inside expected band --------------------------- #


def test_all_severities_are_in_defined_tiers() -> None:
    ws = _solo(seed=15)
    allowed = {SEVERITY_MINOR, SEVERITY_MODERATE, SEVERITY_MAJOR, SEVERITY_CATASTROPHIC}
    seen: set[float] = set()
    samples = [
        "diagnosed with bipolar disorder",
        "manic episode lands me in the hospital",
        "develop schizophrenia and hear voices",
        "get OCD therapy at the clinic",
        "diagnosed with PTSD from the war",
        "go into rehab for heroin",
        "overdose on fentanyl",
        "AA chip — one year sober",
        "diagnosed with stage 4 cancer",
        "kidney failure means dialysis now",
        "survive a stroke at fifty-two",
        "had a heart attack walking up the hill",
        "become wheelchair-bound after the accident",
        "lose my hearing in both ears",
        "go blind in my left eye then the right",
        "commit to a mental hospital voluntarily",
        "try electroconvulsive therapy this winter",
        "attempt suicide and survive",
        "start therapy on Tuesdays",
        "live with chronic pain every morning",
    ]
    for text in samples:
        classified = _first_match(text, ws)
        assert classified is not None, f"no match for {text!r}"
        assert classified.severity in allowed, f"{text!r} → {classified.severity}"
        seen.add(classified.severity)
        # Severity skews major per the domain brief: enforce that we
        # actually use the major tier somewhere in the catalog.
    assert SEVERITY_MAJOR in seen
    assert SEVERITY_CATASTROPHIC in seen
    # Ripple horizon must never exceed 12 (catalog contract).
    for _, builder in mch.PATTERNS:
        ca = builder("placeholder", ws)
        assert 0 <= ca.ripple_horizon <= 12


# ----- 6. Negative — unrelated phrasing must NOT match ------------------ #


def test_unrelated_text_does_not_match_any_pattern() -> None:
    ws = _solo(seed=16)
    misses = [
        "spend the afternoon arranging bottle caps",
        "buy groceries and walk the dog",
        "paint the kitchen yellow",
        "read a long novel about ships",
    ]
    for text in misses:
        assert _first_match(text, ws) is None, f"unexpected match on {text!r}"


def test_sobriety_milestone_is_positive_karma_and_bumps_floor() -> None:
    # Confirms the milestone +karma + lifestyle handoff. Sobriety is the
    # one clear positive-karma path in this domain so it deserves a pin.
    ws = _solo(seed=17)
    before_karma = ws.protagonist().karma
    classified = _first_match("AA chip for one year sober today", ws)
    assert classified is not None
    classified.apply_mutations(ws)
    assert classified.karma_delta >= 3.0
    assert ws.protagonist().karma > before_karma  # floor bump applied
    assert ws.protagonist().lifestyle_path == "recovery"
    assert "sober" in ws.protagonist().coping_traits
