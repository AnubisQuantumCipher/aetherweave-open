"""FameAgent unit tests.

Validates:
  - Fame decays multiplicatively when no relevant events fire.
  - Achievement-tagged events boost fame above the decay floor.
  - The first crossing of 0.7 emits a single "Famous" social event;
    subsequent crossings of the same threshold do NOT re-fire.
  - fame_score stays clamped to [0, 1] even under stacked scandal events.
"""
from __future__ import annotations

from aetherweave.agents.fame_agent import FameAgent
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _make_world(*, seed: int = 1, year: int = 2000, fame: float = 0.5) -> WorldState:
    prot_id = "prot"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=year - 30,
        is_protagonist=True,
        traits=TraitVector(),
        fame_score=fame,
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_fame_decays_without_events() -> None:
    """No tagged events this year → fame must contract by exactly 5%."""
    ws = _make_world(fame=0.6)
    agent = FameAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert ws.protagonist().fame_score == 0.6 * 0.95


def test_achievement_event_boosts_fame() -> None:
    """An achievement event must push fame above the pure-decay baseline."""
    ws = _make_world(fame=0.3)
    ws.event_log.append(Event(
        year=ws.current_year,
        category="career",
        title="Award",
        description="An award",
        tags=["achievement"],
    ))
    agent = FameAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    # 0.3 * 0.95 = 0.285; + 0.04 = 0.325
    assert ws.protagonist().fame_score > 0.3 * 0.95
    assert abs(ws.protagonist().fame_score - (0.3 * 0.95 + 0.04)) < 1e-9


def test_crossing_threshold_emits_famous_event_exactly_once() -> None:
    """First time fame crosses 0.7, emit 'Famous'. Never again."""
    ws = _make_world(fame=0.65)
    # Two scandal events take 0.65 * 0.95 = 0.6175 to 0.6175 + 0.20 = 0.8175.
    for _ in range(2):
        ws.event_log.append(Event(
            year=ws.current_year,
            category="social",
            title="Scandal",
            description="A scandal",
            tags=["scandal"],
        ))
    agent = FameAgent()
    events_y1 = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    famous = [e for e in events_y1 if e.title == "Famous"]
    assert len(famous) == 1
    assert famous[0].category == "social"
    assert famous[0].ripple_horizon == 6
    assert "fame" in famous[0].tags

    # Next year: still above threshold, but the latch must prevent re-fire.
    ws.event_log.append(Event(
        year=ws.current_year + 1,
        category="social",
        title="Another scandal",
        description="Another scandal",
        tags=["scandal"],
    ))
    events_y2 = agent.tick(ws, ws.current_year + 1, _rng_factory(ws, ws.current_year + 1))
    assert not any(e.title == "Famous" for e in events_y2)


def test_fame_clamped_to_unit_interval() -> None:
    """Stacked scandals must not push fame above 1.0; floor never goes below 0."""
    ws = _make_world(fame=0.9)
    # 20 scandal events would naively push fame far past 1.0.
    for i in range(20):
        ws.event_log.append(Event(
            year=ws.current_year,
            category="social",
            title=f"Scandal {i}",
            description="A scandal",
            tags=["scandal"],
        ))
    agent = FameAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert ws.protagonist().fame_score == 1.0

    # And the floor: a zero-fame protagonist with no events stays at 0.
    ws2 = _make_world(seed=2, year=2001, fame=0.0)
    agent2 = FameAgent()
    agent2.tick(ws2, ws2.current_year, _rng_factory(ws2, ws2.current_year))
    assert ws2.protagonist().fame_score == 0.0
