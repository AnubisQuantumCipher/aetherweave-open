"""LifeContext primitive — structural verdict on protagonist state.

Validates the derive_life_context invariants every agent will rely on:
death short-circuits, dominant conviction wins when sentences stack,
ended sentences release the protagonist, retirement only with no job,
unemployed keeps career agent alive (it generates hire events),
incarceration trumps retirement, immutability, and determinism.
"""
from __future__ import annotations

import pytest

from aetherweave.models import Character, Condition, CrimeRecord, Occupation, WorldState
from aetherweave.simulation.life_context import (
    HOSPITALIZED_SEVERITY_THRESHOLD,
    LifeContext,
    derive_life_context,
)


def _make_world(
    *,
    current_year: int = 2020,
    birth_year: int = 1990,
    death_year: int | None = None,
    crimes: list[CrimeRecord] | None = None,
    occupation: Occupation | None = None,
    chronic_conditions: list[Condition] | None = None,
) -> WorldState:
    prot = Character(
        id="prot",
        name="Test",
        birth_year=birth_year,
        death_year=death_year,
        is_protagonist=True,
    )
    if crimes:
        prot.criminal_history = list(crimes)
    if occupation is not None:
        prot.career.current_occupation = occupation
    if chronic_conditions:
        prot.health.chronic_conditions = list(chronic_conditions)
    return WorldState(
        seed=1,
        current_year=current_year,
        protagonist_id="prot",
        characters={"prot": prot},
    )


def _employed() -> Occupation:
    return Occupation(title="Engineer", sector="tech", income=80_000.0, prestige=0.5)


def test_deceased_short_circuits_everything():
    world = _make_world(current_year=2050, birth_year=1990, death_year=2049)
    ctx = derive_life_context(world)
    assert ctx.status == "deceased"
    assert ctx.driving_cause == "death"
    assert ctx.allowed_event_categories == frozenset()
    assert ctx.income_must_be_zero is True
    assert ctx.investment_growth_factor == 0.0
    # Sanity: a representative set of agents must be suppressed.
    for agent in ("career", "finances", "dating", "achievement_notifier"):
        assert agent in ctx.suppressed_agents


def test_single_caught_crime_mid_sentence_incarcerated():
    crime = CrimeRecord(year=2018, kind="robbery", severity=0.7, caught=True, sentence_years=5)
    world = _make_world(current_year=2020, crimes=[crime])
    ctx = derive_life_context(world)
    assert ctx.status == "incarcerated"
    assert ctx.driving_cause == "robbery"
    # 2018 + 5 = release in 2023; 2020 is year 3 of a 5-year term.
    assert ctx.sentence_year_of_term == 3
    assert ctx.sentence_total_years == 5
    assert ctx.remaining_sentence_years == 3
    assert ctx.active_conviction is crime
    assert "career" in ctx.suppressed_agents
    assert "finances" in ctx.suppressed_agents
    assert ctx.income_must_be_zero is True


def test_stacked_sentences_dominant_is_longest_remaining():
    # Two overlapping caught crimes. The 10-year fraud has more
    # remaining time than the 3-year assault and so must dominate.
    short_crime = CrimeRecord(year=2019, kind="assault", severity=0.4, caught=True, sentence_years=3)
    long_crime = CrimeRecord(year=2018, kind="fraud", severity=0.8, caught=True, sentence_years=10)
    world = _make_world(current_year=2020, crimes=[short_crime, long_crime])
    ctx = derive_life_context(world)
    assert ctx.status == "incarcerated"
    assert ctx.driving_cause == "fraud"
    # Dominant is fraud (2018+10=2028); year_of_term tracks fraud, not assault.
    assert ctx.sentence_year_of_term == 3
    assert ctx.sentence_total_years == 10
    assert ctx.remaining_sentence_years == 8
    assert ctx.active_conviction is long_crime


def test_ended_sentence_returns_protagonist_to_free():
    crime = CrimeRecord(year=2010, kind="theft", severity=0.3, caught=True, sentence_years=5)
    world = _make_world(
        current_year=2020,
        crimes=[crime],
        occupation=_employed(),
    )
    ctx = derive_life_context(world)
    assert ctx.status == "free"
    assert ctx.active_conviction is None
    assert ctx.driving_cause is None
    assert ctx.income_must_be_zero is False


def test_uncaught_crime_never_incarcerates():
    crime = CrimeRecord(year=2018, kind="fraud", severity=0.9, caught=False, sentence_years=10)
    world = _make_world(
        current_year=2020,
        crimes=[crime],
        occupation=_employed(),
    )
    ctx = derive_life_context(world)
    assert ctx.status == "free"
    assert ctx.active_conviction is None


def test_age_67_no_job_retired():
    world = _make_world(current_year=2057, birth_year=1990)  # age 67
    ctx = derive_life_context(world)
    assert ctx.status == "retired"
    assert ctx.driving_cause == "age"
    assert "career" in ctx.suppressed_agents
    # Retirees still earn from pension/investments.
    assert ctx.income_must_be_zero is False
    assert ctx.investment_growth_factor == 1.0


def test_age_30_no_job_unemployed_career_not_suppressed():
    world = _make_world(current_year=2020, birth_year=1990)  # age 30, no job
    ctx = derive_life_context(world)
    assert ctx.status == "unemployed"
    assert ctx.driving_cause == "no_job"
    # Career CAN fire — it generates hire/job-search events.
    assert "career" not in ctx.suppressed_agents
    assert "career" in ctx.allowed_event_categories
    assert ctx.income_must_be_zero is True


def test_age_30_with_job_free():
    world = _make_world(current_year=2020, birth_year=1990, occupation=_employed())
    ctx = derive_life_context(world)
    assert ctx.status == "free"
    assert ctx.suppressed_agents == frozenset()
    assert ctx.income_must_be_zero is False
    assert "career" in ctx.allowed_event_categories


def test_incarcerated_trumps_retirement():
    # Age 70 (would otherwise be retired) but mid-sentence on a long term.
    crime = CrimeRecord(year=2055, kind="fraud", severity=0.7, caught=True, sentence_years=10)
    world = _make_world(current_year=2060, birth_year=1990, crimes=[crime])
    ctx = derive_life_context(world)
    assert ctx.status == "incarcerated"
    assert ctx.driving_cause == "fraud"


def test_investment_growth_factor_zero_when_incarcerated_else_one():
    crime = CrimeRecord(year=2018, kind="robbery", severity=0.6, caught=True, sentence_years=5)
    locked = derive_life_context(_make_world(current_year=2020, crimes=[crime]))
    free = derive_life_context(_make_world(current_year=2020, occupation=_employed()))
    retired = derive_life_context(_make_world(current_year=2057, birth_year=1990))
    unemployed = derive_life_context(_make_world(current_year=2020, birth_year=1990))
    assert locked.investment_growth_factor == 0.0
    assert free.investment_growth_factor == 1.0
    assert retired.investment_growth_factor == 1.0
    assert unemployed.investment_growth_factor == 1.0


def test_derive_is_deterministic_on_same_world():
    crime = CrimeRecord(year=2018, kind="robbery", severity=0.5, caught=True, sentence_years=5)
    world = _make_world(current_year=2020, crimes=[crime])
    a = derive_life_context(world)
    b = derive_life_context(world)
    assert a == b
    # Field-level equivalence (the dataclass equality already implies this,
    # but assert the load-bearing parts explicitly).
    assert a.status == b.status
    assert a.driving_cause == b.driving_cause
    assert a.sentence_year_of_term == b.sentence_year_of_term
    assert a.allowed_event_categories == b.allowed_event_categories
    assert a.suppressed_agents == b.suppressed_agents


def test_life_context_is_frozen():
    world = _make_world(current_year=2020, occupation=_employed())
    ctx = derive_life_context(world)
    with pytest.raises((AttributeError, Exception)):
        ctx.status = "deceased"  # type: ignore[misc]
    with pytest.raises((AttributeError, Exception)):
        ctx.income_must_be_zero = True  # type: ignore[misc]


def test_isinstance_lifecontext():
    # Cheap sanity check that the constructor wires up the dataclass.
    world = _make_world(current_year=2020, occupation=_employed())
    ctx = derive_life_context(world)
    assert isinstance(ctx, LifeContext)


# --- Hospitalized status (chronic condition severity >= threshold) -----------


def _severe_condition(name: str = "advanced_cancer", severity: float = 0.7) -> Condition:
    return Condition(
        name=name,
        severity=severity,
        onset_year=2018,
        chronic=True,
        treatable=True,
    )


def test_severe_chronic_condition_triggers_hospitalized():
    cond = _severe_condition()
    world = _make_world(
        current_year=2020, birth_year=1990, chronic_conditions=[cond]
    )
    ctx = derive_life_context(world)
    assert ctx.status == "hospitalized"
    assert ctx.driving_cause == cond.name
    # Health, family, social, world, chaos must remain.
    for cat in ("health", "family", "social", "world", "chaos"):
        assert cat in ctx.allowed_event_categories
    # Freedom-of-movement / leisure surfaces are silenced.
    for agent in ("dating", "travel", "hobbies", "cultural"):
        assert agent in ctx.suppressed_agents
    # Disability pay / sick leave still flows; assets keep compounding.
    assert ctx.income_must_be_zero is False
    assert ctx.investment_growth_factor == 1.0


def test_dating_suppressed_under_hospitalized_property():
    # PROPERTY: dating MUST be in suppressed_agents for any hospitalized
    # context. This is the SSOT contract — agents read it and refuse to
    # emit. We sweep a small parameter grid so the property is exercised
    # across severity, age, and condition-stack shapes.
    cases = [
        (0.5, 1990, 2020, [_severe_condition(severity=0.5)]),
        (0.9, 1985, 2025, [_severe_condition(severity=0.9)]),
        (0.6, 1970, 2040, [
            _severe_condition(name="ms", severity=0.6),
            _severe_condition(name="heart_failure", severity=0.55),
        ]),
        # Below threshold (0.4) stays free — the property is conditional
        # on the hospitalized status itself triggering.
        (0.4, 1990, 2020, [_severe_condition(severity=0.4)]),
    ]
    saw_hospitalized = False
    for severity_high, birth, year, conds in cases:
        world = _make_world(
            current_year=year, birth_year=birth, chronic_conditions=conds
        )
        ctx = derive_life_context(world)
        if ctx.status == "hospitalized":
            saw_hospitalized = True
            assert "dating" in ctx.suppressed_agents
            assert "travel" in ctx.suppressed_agents
            assert "hobbies" in ctx.suppressed_agents
            assert "cultural" in ctx.suppressed_agents
        else:
            # Sub-threshold: no chronic-induced suppression.
            assert ctx.status != "hospitalized"
    # The grid MUST contain at least one hospitalized case so the
    # assertion above actually runs.
    assert saw_hospitalized, "fixture grid never produced hospitalized status"


def test_subthreshold_chronic_does_not_hospitalize():
    # Severity strictly below the threshold leaves the protagonist free
    # (or unemployed / retired by other rules). We pin the exact band.
    just_under = HOSPITALIZED_SEVERITY_THRESHOLD - 0.01
    cond = _severe_condition(severity=just_under)
    world = _make_world(
        current_year=2020,
        birth_year=1990,
        occupation=_employed(),
        chronic_conditions=[cond],
    )
    ctx = derive_life_context(world)
    assert ctx.status == "free"


def test_incarcerated_trumps_hospitalized():
    # Severe chronic condition AND active sentence — incarceration wins
    # because the legal lock is the dominant freedom constraint.
    cond = _severe_condition(severity=0.8)
    crime = CrimeRecord(
        year=2018, kind="fraud", severity=0.7, caught=True, sentence_years=10
    )
    world = _make_world(
        current_year=2020,
        birth_year=1990,
        crimes=[crime],
        chronic_conditions=[cond],
    )
    ctx = derive_life_context(world)
    assert ctx.status == "incarcerated"
    assert ctx.driving_cause == "fraud"


def test_deceased_trumps_hospitalized():
    # Even a severe chronic condition cannot un-kill the protagonist.
    cond = _severe_condition(severity=0.95)
    world = _make_world(
        current_year=2050,
        birth_year=1990,
        death_year=2049,
        chronic_conditions=[cond],
    )
    ctx = derive_life_context(world)
    assert ctx.status == "deceased"


def test_hospitalized_picks_worst_condition_when_stacked():
    # When multiple severe conditions are present, the highest-severity
    # one drives the narration.
    mild_severe = _severe_condition(name="ms", severity=0.55)
    worst = _severe_condition(name="advanced_cancer", severity=0.85)
    world = _make_world(
        current_year=2020,
        birth_year=1990,
        chronic_conditions=[mild_severe, worst],
    )
    ctx = derive_life_context(world)
    assert ctx.status == "hospitalized"
    assert ctx.driving_cause == "advanced_cancer"
