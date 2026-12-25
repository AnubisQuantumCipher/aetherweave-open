"""Corrected ruleset's terminal chronology and context-aware records."""
import pytest
from aetherweave.agents.narrative_weaver import NarrativeWeaver
from aetherweave.models import ActionIntent, CrimeRecord, Event
from aetherweave.models.career import Occupation
from aetherweave.models.health import Condition
from aetherweave.simulation import engine, living_relationships
from aetherweave.simulation.actions import derive_options
from aetherweave.simulation.life_context import derive_life_context


def adult(seed=42, version=2):
    w = engine.create_initial_world(seed, ruleset_version=version)
    w.protagonist().birth_year = w.current_year - 18
    return w


def test_terminal_year_closes_after_living_events_and_preserves_evidence(monkeypatch):
    w = adult()
    target = next(c["id"] for c in living_relationships.contacts(w) if c["age"] >= 5)
    living_relationships.interact(w, target, "make_promise")
    source_index = len(w.event_log)-1
    monkeypatch.setattr(engine, "mortality_probability", lambda *a, **k: 1.0)
    result = engine.default_director(w).run_year()
    assert result.death_occurred
    assert w.protagonist().death_year == result.year
    assert w.protagonist().health.vitality == 0
    assert w.protagonist().finances.annual_income == 0
    assert w.protagonist().career.current_occupation is None
    terminal = next(i for i,e in enumerate(result.events) if "terminal_year" in e.tags)
    assert all(e.origin == "rule:living_relationships" and "cancelled" in e.tags
               for e in result.events[terminal+1:])
    cancelled = result.events[terminal+1]
    assert cancelled.cause_id == source_index
    assert any("death" in m.tags for m in w.protagonist().memories)
    assert "life ended at age 18" in result.narrative
    assert "At age 18" in NarrativeWeaver.canonical_summary(w)
    before = w.model_dump_json()
    with pytest.raises(RuntimeError):
        engine.default_director(w).run_year()
    assert w.model_dump_json() == before


def test_hospitalized_no_new_job_or_attendance_but_earned_graduation_is_recorded(monkeypatch):
    w = adult()
    p = w.protagonist()
    p.education_record.years_attended = 13
    p.health.chronic_conditions = [Condition(name="fixture", severity=.95, onset_year=w.current_year)]
    monkeypatch.setattr(engine, "mortality_probability", lambda *a, **k: 0.0)
    result = engine.default_director(w).run_year()
    p = w.protagonist()
    assert derive_life_context(w).status == "hospitalized"
    assert "is hospitalized" in NarrativeWeaver.canonical_summary(w)
    assert p.career.current_occupation is None and p.finances.annual_income == 0
    assert p.education_record.years_attended == 13 and p.education_record.college_years == 0
    assert p.education_record.highest_degree == "Secondary"
    assert any(e.title == "Finished high school" for e in result.events)


def test_hospitalized_existing_job_preserves_bounded_sick_pay(monkeypatch):
    w = adult()
    p = w.protagonist()
    p.career.current_occupation = Occupation(title="Fixture", sector="tech", income=30000.)
    p.health.chronic_conditions = [Condition(name="fixture", severity=.95, onset_year=w.current_year)]
    monkeypatch.setattr(engine, "mortality_probability", lambda *a, **k: 0.0)
    engine.default_director(w).run_year()
    p=w.protagonist()
    assert p.career.current_occupation.title == "Fixture"
    assert p.finances.annual_income == 15000.


def test_prison_gates_direct_choice_and_attendance_preserves_earned_degree(monkeypatch):
    w = adult()
    p = w.protagonist()
    p.education_record.years_attended = 13
    p.traits.conscientiousness = 1.
    p.criminal_history = [CrimeRecord(year=w.current_year, kind="fixture", caught=True, sentence_years=4)]
    assert {a.category for a in derive_options(w, 18)} == {"health", "family"}
    before = w.model_dump_json()
    with pytest.raises(engine.TurnAbortedError):
        engine.default_director(w).run_year(ActionIntent(category="career", description="Test", intensity=1.))
    assert w.model_dump_json() == before
    monkeypatch.setattr(engine, "mortality_probability", lambda *a, **k: 0.0)
    result = engine.default_director(w).run_year(ActionIntent(category="family", description="Family time", intensity=1.))
    p = w.protagonist()
    assert p.education_record.years_attended == 13 and p.education_record.college_years == 0
    assert p.finances.annual_income == 0 and p.career.current_occupation is None
    assert any(e.title == "Finished high school" for e in result.events)
    assert "0 sentence(s) served" in NarrativeWeaver.canonical_summary(w)


def test_terminal_income_gate_uses_actual_final_context(monkeypatch):
    class LoseJob:
        name = "fixture"
        def tick(self, world, year, rng_factory):
            world.protagonist().career.current_occupation = None
            return [Event(year=year, category="career", title="Lost fixture job", description="Lost job.")]
    w = adult()
    p=w.protagonist()
    p.career.current_occupation = Occupation(title="Fixture", sector="tech", income=30000.)
    p.finances.annual_income = 30000.
    monkeypatch.setattr(engine, "mortality_probability", lambda *a, **k: 0.0)
    engine.Director(w, agents=[LoseJob()]).run_year()
    assert derive_life_context(w).income_must_be_zero
    assert w.protagonist().finances.annual_income == 0.
    assert any(e.title == "Lost fixture job" for e in w.event_log)


def test_explicit_v1_replay_preserves_historical_mortality_order(monkeypatch):
    w=adult(version=1)
    monkeypatch.setattr(engine, "mortality_probability", lambda *a, **k: 1.0)
    result=engine.default_director(w).run_year()
    assert w.schema_version == 1
    first_death=next(i for i,e in enumerate(result.events) if e.title.startswith("Death by"))
    assert any(e.title.startswith("Hired:") for e in result.events[first_death+1:])


def test_forbidden_event_aborts_whole_candidate_not_just_record(monkeypatch):
    class BadContextAgent:
        name = "synthetic"
        def tick(self, world, year, rng_factory):
            world.protagonist().finances.post("liquid_savings", credit=100_000)
            return [Event(year=year, category="career", title="Hidden forbidden job",
                          description="Never accept this in custody.")]
    w=adult()
    w.protagonist().criminal_history = [CrimeRecord(year=w.current_year, kind="fixture", caught=True, sentence_years=4)]
    before=w.model_dump_json()
    monkeypatch.setattr(engine, "mortality_probability", lambda *a, **k:0.0)
    with pytest.raises(engine.TurnAbortedError, match="unavailable event"):
        engine.Director(w, agents=[BadContextAgent()]).run_year()
    assert w.model_dump_json()==before


def test_mortality_and_vitality_are_distinct_named_random_lanes(monkeypatch):
    from aetherweave.utils.rng import make_rng
    seen=[]
    def track(seed, year, category):
        rng=make_rng(seed,year,category)
        seen.append((category,make_rng(seed,year,category).random()))
        return rng
    monkeypatch.setattr(engine,"make_rng",track)
    w=adult()
    engine.default_director(w).run_year()
    health=[first for category,first in seen if category=="health"]
    death=[first for category,first in seen if category=="mortality"]
    assert health and len(death)==1
    assert all(first!=death[0] for first in health)
    replay=make_rng(42,2000,"mortality").random()
    assert death==[replay]
