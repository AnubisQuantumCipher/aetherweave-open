"""CoherenceAgent unit tests.

Validates the in-prison coherence projection:
  - No criminal_history → no events, no state change.
  - Uncaught criminal_history → no events.
  - Active sentence (start_year=2020, sentence_years=10) at year 2023
    emits exactly one 'Year 4 of 10 behind bars' event, freezes the
    current occupation, and zeroes annual_income.
  - Sentence expired (year 2030, after the 10-year window) → no events.
  - Determinism: identical worlds → identical event title and impacts.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.coherence_agent import CoherenceAgent
from aetherweave.models import (
    Character,
    CrimeRecord,
    FinancesState,
    Occupation,
    TraitVector,
    WorldState,
)
from aetherweave.models.career import CareerState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _world(
    seed: int,
    *,
    current_year: int,
    criminal_history: list[CrimeRecord] | None = None,
    with_job: bool = False,
    with_income: float = 0.0,
) -> WorldState:
    prot_id = f"prot_{seed}"
    career = CareerState()
    if with_job:
        career = CareerState(
            current_occupation=Occupation(
                title="paralegal", sector="service", income=45.0, prestige=0.3
            ),
        )
    finances = FinancesState(annual_income=with_income)
    prot = Character(
        id=prot_id,
        name="Inmate Subject",
        birth_year=1985,
        is_protagonist=True,
        traits=TraitVector(),
        career=career,
        finances=finances,
        criminal_history=criminal_history or [],
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_no_criminal_history_emits_nothing() -> None:
    ws = _world(seed=1, current_year=2023, with_job=True, with_income=50.0)
    agent = CoherenceAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events == []
    # Career + income untouched when no sentence is active.
    assert ws.protagonist().career.current_occupation is not None
    assert ws.protagonist().finances.annual_income == 50.0


def test_uncaught_history_emits_nothing() -> None:
    """A CrimeRecord with caught=False is not a sentence — no enforcement."""
    history = [CrimeRecord(year=2020, kind="petty_theft", caught=False, sentence_years=0)]
    ws = _world(
        seed=2,
        current_year=2023,
        criminal_history=history,
        with_job=True,
        with_income=42.0,
    )
    agent = CoherenceAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events == []
    assert ws.protagonist().career.current_occupation is not None
    assert ws.protagonist().finances.annual_income == 42.0


def test_active_sentence_emits_year_n_of_m_and_freezes_career() -> None:
    """year=2023 inside a 2020+10 sentence → 'Year 4 of 10 behind bars'."""
    history = [CrimeRecord(year=2020, kind="armed_robbery", caught=True, sentence_years=10)]
    ws = _world(
        seed=3,
        current_year=2023,
        criminal_history=history,
        with_job=True,
        with_income=60.0,
    )
    agent = CoherenceAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert len(events) == 1
    ev = events[0]
    assert ev.title == "Year 4 of 10 behind bars"
    assert ev.category == "chaos"
    assert "prison" in ev.tags
    assert "in_custody" in ev.tags
    assert "armed_robbery" in ev.tags
    assert ev.impacts["stress_load"] == 0.15
    assert ev.impacts["mental_stability"] == -3.0
    # Career frozen + income zeroed for the served year.
    assert ws.protagonist().career.current_occupation is None
    assert ws.protagonist().finances.annual_income == 0.0


def test_expired_sentence_emits_nothing() -> None:
    """At year 2030 the 2020+10 sentence has ended (window is [2020,2030))."""
    history = [CrimeRecord(year=2020, kind="armed_robbery", caught=True, sentence_years=10)]
    ws = _world(
        seed=4,
        current_year=2030,
        criminal_history=history,
        with_job=True,
        with_income=75.0,
    )
    agent = CoherenceAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events == []
    assert ws.protagonist().career.current_occupation is not None
    assert ws.protagonist().finances.annual_income == 75.0


def test_determinism_same_state_same_event() -> None:
    """Two independent worlds with identical state must produce the same
    event title + impacts under CoherenceAgent — it's a pure projection.
    """
    history_a = [CrimeRecord(year=2020, kind="fraud", caught=True, sentence_years=6)]
    history_b = [CrimeRecord(year=2020, kind="fraud", caught=True, sentence_years=6)]
    ws_a = _world(seed=9, current_year=2024, criminal_history=history_a, with_income=30.0)
    ws_b = _world(seed=9, current_year=2024, criminal_history=history_b, with_income=30.0)
    agent_a = CoherenceAgent()
    agent_b = CoherenceAgent()
    ev_a = agent_a.tick(ws_a, ws_a.current_year, _rng_factory(ws_a, ws_a.current_year))
    ev_b = agent_b.tick(ws_b, ws_b.current_year, _rng_factory(ws_b, ws_b.current_year))
    assert len(ev_a) == 1 and len(ev_b) == 1
    assert ev_a[0].title == ev_b[0].title == "Year 5 of 6 behind bars"
    assert ev_a[0].impacts == ev_b[0].impacts
    assert ev_a[0].tags == ev_b[0].tags
