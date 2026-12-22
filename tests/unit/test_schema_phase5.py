"""Phase 5 schema migration tests.

Verify the 10 new model types construct with safe defaults, that
Character and WorldState pick up the new fields without breaking
prior construction, and that pre-phase saves still round-trip.
"""
from __future__ import annotations

from aetherweave.models import (
    Aspiration,
    Character,
    CrimeRecord,
    EducationRecord,
    FinancesState,
    Hobby,
    Location,
    NewsItem,
    Pet,
    Religion,
    SkillProgress,
    SubstanceHabit,
    WorldState,
)


def test_new_models_construct_with_safe_defaults():
    er = EducationRecord()
    assert er.years_attended == 0
    assert er.highest_degree == ""
    assert er.gpa == 0.0
    assert er.schools == []

    cr = CrimeRecord(year=2020, kind="theft")
    assert cr.severity == 0.5
    assert cr.caught is False
    assert cr.sentence_years == 0

    asp = Aspiration(id="a1", title="Climb K2")
    assert asp.target_year == 0
    assert asp.progress == 0.0
    assert asp.achieved is False

    hb = Hobby(id="h1", name="painting")
    assert hb.engagement_level == 0.5
    assert hb.years_practiced == 0

    pet = Pet(id="p1", species="dog", name="Rex", adopted_year=2018)
    assert pet.bond_level == 0.5

    sh = SubstanceHabit(substance="caffeine")
    assert sh.severity == 0.0
    assert sh.started_year == 0
    assert sh.in_recovery is False

    sp = SkillProgress(skill="guitar")
    assert sp.level == 0.0
    assert sp.ceiling == 10.0
    assert sp.learning_rate == 0.08

    ni = NewsItem(year=2026, headline="World turns")
    assert ni.valence == 0.0
    assert ni.tags == []

    loc = Location(id="hometown", name="Springfield")
    assert loc.type == "city"
    assert loc.opportunity_score == 0.5
    assert loc.cost_of_living == 1.0

    rel = Religion(id="agnostic", name="Agnostic")
    assert rel.devotion_required == 0.5
    assert rel.tags == []


def test_character_minimal_construction_still_works():
    """Pre-phase Character() args must continue to build a valid object."""
    c = Character(id="prot", name="Alex", birth_year=1990, is_protagonist=True)
    # Pre-existing surfaces intact
    assert c.skills == {}
    assert c.goals == []
    # New defaults attached
    assert c.aspirations == []
    assert c.criminal_history == []
    assert isinstance(c.education_record, EducationRecord)
    assert c.fame_score == 0.0
    assert isinstance(c.finances, FinancesState)
    assert c.hobbies == []
    assert c.location_id == "hometown"
    assert c.pets == []
    assert c.religion_id is None
    assert c.skills_ladder == {}
    assert c.substances == []


def test_worldstate_minimal_construction_still_works():
    """WorldState(seed, current_year, protagonist_id) must still build."""
    ws = WorldState(seed=1, current_year=2000, protagonist_id="p")
    # Pre-existing surfaces intact
    assert ws.location == "hometown"
    assert ws.schema_version == 1
    # New defaults attached
    assert ws.locations == {}
    assert ws.news_feed == []
    assert ws.pandemic_state is None


def test_pre_phase_save_roundtrip():
    """A minimal dump from before Phase 5 must validate cleanly back."""
    legacy_dump = {
        "seed": 7,
        "current_year": 2024,
        "protagonist_id": "p",
        "characters": {
            "p": {
                "id": "p",
                "name": "Legacy",
                "birth_year": 1985,
                "is_protagonist": True,
            }
        },
    }
    ws = WorldState.model_validate(legacy_dump)
    assert ws.protagonist().name == "Legacy"
    assert ws.locations == {}
    assert ws.news_feed == []
    assert ws.pandemic_state is None
    assert ws.protagonist().fame_score == 0.0
    assert ws.protagonist().location_id == "hometown"
