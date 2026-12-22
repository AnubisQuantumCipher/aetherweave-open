"""FuneralAgent unit tests.

Asserts the contract:
  - A non-pet loss event this year fires exactly one "Funeral attended"
    Event with the documented shape.
  - A pet-only loss this year does NOT fire — pets get their own ritual
    inside PetsAgent.
  - The agent is idempotent: re-ticking the same world after the
    funeral has been logged emits nothing.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.funeral_agent import FuneralAgent
from aetherweave.models import (
    Character,
    Event,
    TraitVector,
    WorldState,
)
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _world(seed: int, *, current_year: int = 2000) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Protagonist",
        birth_year=current_year - 30,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_human_loss_fires_funeral() -> None:
    """A non-pet 'loss' event this year produces exactly one Funeral."""
    ws = _world(seed=1, current_year=2000)
    ws.event_log.append(Event(
        year=2000,
        category="family",
        title="Lost Mother",
        description="Mother died.",
        tags=["loss", "grief"],
        ripple_horizon=5,
    ))

    events = FuneralAgent().tick(ws, year=2000, rng_factory=_rng_factory(ws, 2000))

    assert len(events) == 1
    ev = events[0]
    assert ev.category == "family"
    assert ev.title == "Funeral attended"
    assert "funeral" in ev.tags
    assert "ritual" in ev.tags
    assert ev.ripple_horizon == 1
    assert ev.impacts == {"mental_stability": -2.0}
    assert ev.year == 2000


def test_pet_loss_does_not_fire_funeral() -> None:
    """A loss tagged 'pet' is handled by PetsAgent — Funeral stays silent."""
    ws = _world(seed=2, current_year=2000)
    ws.event_log.append(Event(
        year=2000,
        category="family",
        title="Lost Buddy",
        description="Dog died.",
        tags=["loss", "pet"],
        ripple_horizon=3,
    ))

    events = FuneralAgent().tick(ws, year=2000, rng_factory=_rng_factory(ws, 2000))

    assert events == []


def test_idempotent_after_funeral_logged() -> None:
    """Once a Funeral event sits in the log for the year, re-ticking does
    not produce a second one. This protects against save/load and any
    tick-replay path."""
    ws = _world(seed=3, current_year=2000)
    ws.event_log.append(Event(
        year=2000,
        category="family",
        title="Lost Father",
        description="Father died.",
        tags=["loss", "grief"],
        ripple_horizon=5,
    ))

    agent = FuneralAgent()
    first = agent.tick(ws, year=2000, rng_factory=_rng_factory(ws, 2000))
    assert len(first) == 1
    # Simulate the Director writing the emitted event back into the log.
    ws.event_log.append(first[0])

    second = agent.tick(ws, year=2000, rng_factory=_rng_factory(ws, 2000))
    assert second == []


def test_no_loss_event_emits_nothing() -> None:
    """An empty event log for the year produces no funeral."""
    ws = _world(seed=4, current_year=2000)
    # An unrelated event from this year should not trigger.
    ws.event_log.append(Event(
        year=2000,
        category="career",
        title="Promotion",
        description="A good day at work.",
        tags=["promo", "achievement"],
        ripple_horizon=2,
    ))

    events = FuneralAgent().tick(ws, year=2000, rng_factory=_rng_factory(ws, 2000))
    assert events == []


def test_prior_year_loss_does_not_fire() -> None:
    """A loss event from a prior year does NOT retroactively trigger a
    funeral this year — funerals are a same-year ritual."""
    ws = _world(seed=5, current_year=2000)
    ws.event_log.append(Event(
        year=1999,
        category="family",
        title="Lost Aunt",
        description="Aunt died last year.",
        tags=["loss", "grief"],
        ripple_horizon=5,
    ))

    events = FuneralAgent().tick(ws, year=2000, rng_factory=_rng_factory(ws, 2000))
    assert events == []
