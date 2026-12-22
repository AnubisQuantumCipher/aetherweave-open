"""TherapyAgent unit tests.

Validates:
  - High stress (above the 0.5 gate) eventually triggers a "Started
    therapy" event within a small horizon.
  - Low mental_stability (below the 40 gate) also opens the door.
  - A calm protagonist (below both gates) never triggers.
  - When the event fires, its impacts dict carries the stress_load and
    mental_stability deltas the engine pipeline will apply.
  - Determinism: same seed + same protagonist → same emission sequence.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.therapy_agent import TherapyAgent
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.simulation.events import apply_event_impacts
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector | None = None,
    starting_stress: float = 0.15,
    starting_mental: float = 80.0,
    current_year: int = 2000,
    birth_year: int = 1980,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=traits if traits is not None else TraitVector(),
    )
    prot.health.stress_load = starting_stress
    prot.health.mental_stability = starting_mental
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _collect_therapy_events(
    agent: TherapyAgent, ws: WorldState, *, years: int
) -> list[Event]:
    """Run the agent for ``years`` ticks and return every therapy event emitted."""
    out: list[Event] = []
    for offset in range(years):
        year = ws.current_year + offset
        emitted = agent.tick(ws, year, _rng_factory(ws, year))
        out.extend(ev for ev in emitted if "therapy" in ev.tags)
    return out


def test_high_stress_triggers_therapy_within_horizon() -> None:
    """Stress above 0.5 opens the gate. At base 30%/year, missing 20
    consecutive years has probability 0.7^20 ~ 8e-4 — robust at any seed.
    """
    ws = _solo_world(seed=1, starting_stress=0.85)
    agent = TherapyAgent()
    events = _collect_therapy_events(agent, ws, years=20)
    assert len(events) >= 1
    first = events[0]
    assert first.category == "health"
    assert first.title == "Started therapy"
    assert "therapy" in first.tags
    assert "recovery" in first.tags
    assert first.ripple_horizon == 3


def test_low_mental_stability_triggers_therapy() -> None:
    """The mental_stability < 40 branch of the gate also opens uptake,
    even when stress sits well below 0.5.
    """
    ws = _solo_world(seed=2, starting_stress=0.10, starting_mental=25.0)
    agent = TherapyAgent()
    events = _collect_therapy_events(agent, ws, years=20)
    assert len(events) >= 1


def test_calm_protagonist_never_triggers_therapy() -> None:
    """With stress 0.15 and mental_stability 80, both gates are closed
    and no roll happens — the event list stays empty across many ticks.
    """
    ws = _solo_world(seed=3, starting_stress=0.15, starting_mental=80.0)
    agent = TherapyAgent()
    events = _collect_therapy_events(agent, ws, years=50)
    assert events == []


def test_therapy_event_reduces_stress_when_impacts_applied() -> None:
    """The emitted event carries the documented impacts. Routing it
    through ``apply_event_impacts`` (which the engine uses) writes the
    stress drop and mental boost the rest of the system expects.
    """
    ws = _solo_world(seed=4, starting_stress=0.85, starting_mental=50.0)
    agent = TherapyAgent()
    events = _collect_therapy_events(agent, ws, years=20)
    assert len(events) >= 1
    first = events[0]
    assert first.impacts.get("stress_load") == -0.10
    assert first.impacts.get("mental_stability") == 2.0

    # Now actually apply via the engine pipeline and confirm the writes.
    fresh_ws = _solo_world(seed=5, starting_stress=0.85, starting_mental=50.0)
    prot = fresh_ws.protagonist()
    before_stress = prot.health.stress_load
    before_mental = prot.health.mental_stability
    apply_event_impacts(fresh_ws, first)
    assert prot.health.stress_load < before_stress
    assert abs(prot.health.stress_load - (before_stress - 0.10)) < 1e-9
    assert prot.health.mental_stability > before_mental
    assert abs(prot.health.mental_stability - (before_mental + 2.0)) < 1e-9


def test_therapy_agent_is_deterministic_across_replays() -> None:
    """Same seed + identical world → identical therapy emission sequence.
    The RNG is pulled from ``rng_factory("therapy")`` so a replay locks in
    the exact same hit/miss pattern.
    """
    years_to_run = 25

    def _run(seed: int) -> list[tuple[int, str]]:
        ws = _solo_world(seed=seed, starting_stress=0.85, starting_mental=50.0)
        agent = TherapyAgent()
        out: list[tuple[int, str]] = []
        for offset in range(years_to_run):
            year = ws.current_year + offset
            emitted = agent.tick(ws, year, _rng_factory(ws, year))
            for ev in emitted:
                out.append((year, ev.title))
        return out

    run_a = _run(seed=99)
    run_b = _run(seed=99)
    assert run_a == run_b
    assert len(run_a) >= 1, "expected at least one therapy hit in 25 high-stress years"
