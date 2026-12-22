"""CareerAgent unit tests.

Validates:
  - Fresh tick on a young world runs without crashing.
  - Over 20 years a starting 18-year-old gets at least one career event
    of kind in {hire, promo, flat} — i.e. the career stream is alive.
  - Director skips inline career when CareerAgent is registered (no
    double-history-append).
  - Life-stage routing: a 4-year-old emits zero events; a 75-year-old
    employee is retired exactly once.
"""
from __future__ import annotations

from aetherweave.agents import CareerAgent
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.models.career import CareerState, Occupation
from aetherweave.simulation import Director, create_initial_world
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _make_world(seed: int, birth_year: int, current_year: int, **char_overrides) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=birth_year,
        is_protagonist=True,
        traits=char_overrides.get("traits", TraitVector()),
        career=char_overrides.get("career", CareerState()),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_career_agent_ticks_on_fresh_world() -> None:
    """Smoke: a freshly created world ticks without raising."""
    ws = create_initial_world(seed=1729)
    agent = CareerAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert isinstance(events, list)


def test_career_agent_child_emits_nothing() -> None:
    """Under-6 has no career slice — the agent should return [] silently."""
    ws = _make_world(seed=1, birth_year=2020, current_year=2024)  # age 4
    agent = CareerAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events == []


def test_career_agent_18yo_gets_career_event_in_20_years() -> None:
    """An 18-year-old run for 20 years must produce at least one
    career event whose tags include 'hire', 'promo', or 'flat'.
    Tag-based check (instead of title) because steady years use
    'Steady year in <sector>' and promo titles vary by sector.
    """
    ws = _make_world(
        seed=2024,
        birth_year=1980,
        current_year=1998,  # age 18
        traits=TraitVector(
            conscientiousness=0.6,
            ambition=0.5,
            openness=0.3,
        ),
    )
    agent = CareerAgent()
    seen_kinds: set[str] = set()
    for offset in range(20):
        year = ws.current_year + offset
        events = agent.tick(ws, year, _rng_factory(ws, year))
        for ev in events:
            for tag in ev.tags:
                if tag in {"hire", "promo", "flat", "fire", "pivot"}:
                    seen_kinds.add(tag)
    # The contract: at least one event of the {hire, promo, flat} family.
    expected = {"hire", "promo", "flat"}
    assert seen_kinds & expected, (
        f"no career events of kind {expected} in 20 years; got {seen_kinds}"
    )


def test_career_agent_assigns_sector_on_first_hire() -> None:
    """A protagonist crossing into the transition stage without a job
    must receive a non-'none' sector and a non-empty title.
    """
    ws = _make_world(
        seed=99,
        birth_year=1980,
        current_year=1998,  # age 18, no occupation
        traits=TraitVector(openness=0.5, ambition=0.5, risk_tolerance=0.5),
    )
    agent = CareerAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    occ = ws.protagonist().career.current_occupation
    assert occ is not None
    assert occ.sector != "none"
    assert occ.title  # non-empty
    # Hire emits an Event tagged 'hire' so harness counts stay legible.
    assert any("hire" in ev.tags for ev in events)


def test_director_skips_inline_career_when_agent_registered() -> None:
    """With CareerAgent registered the inline engine career chunk must
    not append a second dict entry to history on a promo year. We seed
    a high performer and verify history entries are CareerEvent objects
    (the agent path), never plain dicts (the inline path).
    """
    ws = _make_world(
        seed=4321,
        birth_year=1980,
        current_year=2010,  # age 30
        traits=TraitVector(conscientiousness=1.0, ambition=1.0),
        career=CareerState(
            current_occupation=Occupation(
                title="senior engineer", sector="tech", income=80.0, prestige=0.6
            ),
            performance_score=0.9,
            human_capital=80.0,
        ),
    )
    director = Director(ws, agents=[CareerAgent()])
    for _ in range(10):
        director.run_year()
    # Every history entry should be a CareerEvent — never a raw dict.
    for entry in ws.protagonist().career.history:
        assert not isinstance(entry, dict), (
            f"inline engine still appended dict: {entry}"
        )


def test_career_agent_retires_late_employee_exactly_once() -> None:
    """A 75-year-old still holding a job gets retired on the first tick
    and the agent emits no further career events.
    """
    ws = _make_world(
        seed=11,
        birth_year=1925,
        current_year=2000,  # age 75
        career=CareerState(
            current_occupation=Occupation(
                title="senior partner", sector="finance", income=100.0, prestige=0.8
            ),
        ),
    )
    agent = CareerAgent()
    events_first = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert len(events_first) == 1
    assert "retire" in events_first[0].tags
    assert ws.protagonist().career.current_occupation is None

    # Subsequent years emit nothing — fully retired.
    events_next = agent.tick(
        ws, ws.current_year + 1, _rng_factory(ws, ws.current_year + 1)
    )
    assert events_next == []
