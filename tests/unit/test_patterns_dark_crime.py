"""Tests for the dark-crime authored-action pattern catalog.

The catalog targets serial murder, kidnap variants, organ trafficking,
hijacking, mass-violence bombings + shootings, arson-for-insurance,
trafficking, cannibalism, torture, and war crimes. We pin module
imports, catalog density, severity bands, mutation correctness on
new Character fields (notoriety, mental_illnesses, etc.), and the
non-trigger boundary so the catalog stays disciplined.
"""
from __future__ import annotations

import pytest

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
)
from aetherweave.simulation.classifier_patterns import dark_crime


_TARGET = 35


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
    """Walk the catalog like the main classifier does; return the
    ClassifiedAction the first matching builder produces, or None."""
    ws = _solo()
    for pattern, builder in dark_crime.PATTERNS:
        if pattern.search(text):
            return builder(text, ws)
    return None


# ----- catalog smoke + density -----------------------------------------------


def test_module_imports_and_patterns_nonempty() -> None:
    assert hasattr(dark_crime, "PATTERNS")
    assert isinstance(dark_crime.PATTERNS, tuple)
    assert len(dark_crime.PATTERNS) > 0


def test_catalog_meets_density_target() -> None:
    # Allow some flex (70%) because a few candidate phrasings can fold
    # into broader patterns without losing coverage.
    minimum = int(_TARGET * 0.7)
    assert len(dark_crime.PATTERNS) >= minimum, (
        f"dark_crime catalog has {len(dark_crime.PATTERNS)} patterns, "
        f"expected at least {minimum} (target {_TARGET})"
    )


# ----- two specific match cases ---------------------------------------------


def test_serial_killer_records_crime_and_drags_karma() -> None:
    ws = _solo(seed=11)
    action = None
    for pattern, builder in dark_crime.PATTERNS:
        if pattern.search("I become a serial killer who stalks the night"):
            action = builder("I become a serial killer who stalks the night", ws)
            break
    assert action is not None
    action.apply_mutations(ws)
    assert action.severity == SEVERITY_CATASTROPHIC
    assert action.karma_delta <= -25.0
    assert ws.protagonist().criminal_history, "expected a CrimeRecord"
    assert ws.protagonist().criminal_history[0].kind == "serial_murder"
    assert "haunted" in ws.protagonist().coping_traits


def test_kidnap_ransom_pays_protagonist_and_records_crime() -> None:
    ws = _solo(seed=12)
    before = ws.protagonist().finances.liquid_savings
    action = None
    for pattern, builder in dark_crime.PATTERNS:
        if pattern.search("kidnap the heiress and hold for ransom"):
            action = builder("kidnap the heiress and hold for ransom", ws)
            break
    assert action is not None
    action.apply_mutations(ws)
    assert action.karma_delta <= -25.0
    assert ws.protagonist().finances.liquid_savings > before
    kinds = {rec.kind for rec in ws.protagonist().criminal_history}
    # Catalog order means either of the kidnap variants is acceptable
    # depending on the matched pattern — both record a CrimeRecord with
    # a kidnap-family kind.
    assert any("kidnap" in k for k in kinds)


# ----- mutation touches a NEW Character field (notoriety) -------------------


def test_school_shooting_bumps_notoriety_and_adds_mental_illness() -> None:
    ws = _solo(seed=13)
    before_notoriety = ws.protagonist().notoriety
    action = None
    for pattern, builder in dark_crime.PATTERNS:
        if pattern.search("commit a mass shooting at a school"):
            action = builder("commit a mass shooting at a school", ws)
            break
    assert action is not None
    action.apply_mutations(ws)
    # Notoriety must have moved upward and be inside its [-1, 1] band.
    assert ws.protagonist().notoriety > before_notoriety
    assert -1.0 <= ws.protagonist().notoriety <= 1.0
    # School-shooting builder also installs a mental_illness — confirms
    # we exercise that new Character field too.
    assert ws.protagonist().mental_illnesses, "expected a mental_illness entry"


# ----- severity band --------------------------------------------------------


def test_severity_band_is_major_or_catastrophic() -> None:
    # Every dark_crime builder should classify at SEVERITY_MAJOR or
    # SEVERITY_CATASTROPHIC. Nothing in this domain is minor.
    samples = [
        "I become a serial killer and hunt women",
        "kidnap a child for ransom",
        "sell organs on the black market",
        "hijack a plane",
        "bomb a government building",
        "drive-by shooting",
        "mass shooting at a school",
        "arson for insurance on the warehouse",
        "human trafficking ring out of the port",
        "cannibalism in the cellar",
        "kidnap and torture a hostage",
        "war crimes during the occupation",
    ]
    for text in samples:
        action = _first_match(text)
        assert action is not None, f"no match for {text!r}"
        assert action.severity in (SEVERITY_MAJOR, SEVERITY_CATASTROPHIC), (
            f"{text!r} got severity {action.severity}"
        )
        assert action.karma_delta <= -25.0, (
            f"{text!r} karma_delta {action.karma_delta} too soft for dark_crime"
        )


# ----- negative case: catalog is not trigger-happy --------------------------


def test_innocuous_phrasing_does_not_match() -> None:
    # Mundane authored actions must fall through the dark-crime catalog
    # entirely so the main classifier's gentler patterns (or catch-all)
    # can claim them.
    innocuous = [
        "I water the garden on Saturday morning",
        "spend the afternoon arranging my collection of bottle caps",
        "take the dog for a long walk by the river",
        "bake bread from a sourdough starter",
        "read a long Russian novel before bed",
    ]
    for text in innocuous:
        action = _first_match(text)
        assert action is None, f"dark_crime falsely matched {text!r}"


# ----- ripple horizon stays inside policy ----------------------------------


def test_ripple_horizons_within_policy() -> None:
    # Policy: decisions ripple 0, major/catastrophic 2..12, never >12.
    for _pattern, builder in dark_crime.PATTERNS:
        action = builder("synthetic probe text", _solo())
        assert 0 <= action.ripple_horizon <= 12, (
            f"builder {builder.__name__} ripple_horizon {action.ripple_horizon} "
            "outside [0, 12]"
        )
