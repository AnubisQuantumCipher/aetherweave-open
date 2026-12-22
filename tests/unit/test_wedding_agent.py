"""WeddingAgent unit tests.

Validates:
  - A marriage-tagged event this year triggers a "Wedding day" emission.
  - Idempotency: re-ticking the same year does NOT double-fire.
  - Decision-category marriage rows must NOT trigger (they're player intents).
  - No marriage-tagged event → no emission.
"""
from __future__ import annotations

from aetherweave.agents.wedding_agent import WeddingAgent
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _make_world(*, seed: int = 1, year: int = 2000) -> WorldState:
    prot_id = "prot"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=year - 30,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_marriage_event_triggers_wedding_day() -> None:
    """A family-category marriage event must produce a paired ceremony beat."""
    ws = _make_world()
    ws.event_log.append(Event(
        year=ws.current_year,
        category="family",
        title="Married",
        description="Test marries Jordan.",
        involved=["prot", "jordan"],
        tags=["family", "marriage"],
        ripple_horizon=3,
    ))
    agent = WeddingAgent()
    out = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert len(out) == 1
    ceremony = out[0]
    assert ceremony.title == "Wedding day"
    assert ceremony.category == "social"
    assert ceremony.description == "Ceremony for the marriage recorded this year: Test marries Jordan."
    assert ceremony.involved == ["prot", "jordan"]
    assert ceremony.year == ws.current_year
    assert ceremony.ripple_horizon == 2
    assert set(ceremony.tags) == {"wedding", "marriage", "ceremony"}
    assert ceremony.impacts == {"mental_stability": 6.0, "stress_load": -0.05}


def test_wedding_day_is_idempotent_within_year() -> None:
    """Re-ticking after the ceremony already landed must NOT double-fire."""
    ws = _make_world()
    ws.event_log.append(Event(
        year=ws.current_year,
        category="family",
        title="Married",
        description="Test marries someone.",
        tags=["family", "marriage"],
    ))
    agent = WeddingAgent()
    first = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert len(first) == 1
    # Simulate the engine appending the emitted event onto the log
    # (the Director normally does this between agents).
    ws.event_log.extend(first)
    second = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert second == []


def test_decision_marriage_does_not_trigger() -> None:
    """A player-intent (decision-category) marriage tag must NOT fire the ceremony."""
    ws = _make_world()
    ws.event_log.append(Event(
        year=ws.current_year,
        category="decision",
        title="Propose to partner",
        description="Player chose to propose.",
        tags=["marriage"],
    ))
    agent = WeddingAgent()
    out = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert out == []


def test_no_marriage_event_yields_nothing() -> None:
    """Quiet year → empty list. The agent must not invent ceremonies."""
    ws = _make_world()
    ws.event_log.append(Event(
        year=ws.current_year,
        category="career",
        title="Promo",
        description="A promotion.",
        tags=["achievement", "promo"],
    ))
    agent = WeddingAgent()
    out = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert out == []


def test_only_this_year_triggers() -> None:
    """A marriage from a prior year must NOT trigger a ceremony in the current tick."""
    ws = _make_world(year=2005)
    # Marriage happened years ago.
    ws.event_log.append(Event(
        year=2000,
        category="family",
        title="Married",
        description="Old marriage.",
        tags=["family", "marriage"],
    ))
    agent = WeddingAgent()
    out = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert out == []
