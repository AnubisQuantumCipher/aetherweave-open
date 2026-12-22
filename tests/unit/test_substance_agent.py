"""SubstanceAgent unit tests.

Validates the coping-trait-driven addiction model:
  - A 'drunkard' coping trait eventually spawns an alcohol SubstanceHabit
    through the 20%/year roll.
  - High-stress lives accumulate severity faster than low-stress lives.
  - A habit whose severity crosses 0.7 emits a Substance crisis event
    tagged ['substance','crisis','trauma'] with vitality impact -3.0.
  - A therapy-tagged event in the same year decreases severity by 0.05.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.substance_agent import SubstanceAgent
from aetherweave.models import Character, Event, SubstanceHabit, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    coping_traits: list[str] | None = None,
    starting_stress: float = 0.5,
    current_year: int = 2000,
    birth_year: int = 1980,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=TraitVector(),
        coping_traits=coping_traits or [],
    )
    prot.health.stress_load = starting_stress
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_drunkard_coping_trait_spawns_alcohol_habit() -> None:
    """Over many ticks at 20%/year, a drunkard protagonist should pick up
    an alcohol habit. Run 50 years to make a miss vanishingly unlikely
    even at the worst-luck seed (miss prob = 0.8^50 < 1e-4).
    """
    ws = _solo_world(seed=11, coping_traits=["drunkard"], starting_stress=0.1)
    agent = SubstanceAgent()
    for offset in range(50):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))

    prot = ws.protagonist()
    alcohol_habits = [h for h in prot.substances if h.substance == "alcohol"]
    assert len(alcohol_habits) == 1
    assert alcohol_habits[0].started_year >= ws.current_year


def test_high_stress_raises_severity_faster_than_low_stress() -> None:
    """Two identical protagonists with the same alcohol habit; the one
    living at stress 0.9 should accumulate severity faster than the one
    at stress 0.1 over the same number of ticks.
    """
    def _life_with_preset_habit(seed: int, stress: float) -> float:
        ws = _solo_world(seed=seed, coping_traits=["drunkard"], starting_stress=stress)
        prot = ws.protagonist()
        prot.substances.append(SubstanceHabit(
            substance="alcohol", severity=0.1, started_year=ws.current_year,
        ))
        agent = SubstanceAgent()
        for offset in range(10):
            year = ws.current_year + offset
            # Pin stress every tick so it doesn't drift from underneath us.
            prot.health.stress_load = stress
            agent.tick(ws, year, _rng_factory(ws, year))
        return prot.substances[0].severity

    high = _life_with_preset_habit(seed=21, stress=0.9)
    low = _life_with_preset_habit(seed=22, stress=0.1)
    assert high > low
    # Sanity: at stress=0.9, 10 ticks of +0.009 each should land near 0.19.
    assert abs(high - 0.19) < 0.02


def test_crisis_event_fires_when_severity_exceeds_threshold() -> None:
    """A habit at severity 0.75 should emit a Substance crisis event with
    the documented tags + impact.
    """
    ws = _solo_world(seed=31, starting_stress=0.0)
    prot = ws.protagonist()
    prot.substances.append(SubstanceHabit(
        substance="alcohol", severity=0.75, started_year=ws.current_year,
    ))
    agent = SubstanceAgent()
    emitted = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    crises = [ev for ev in emitted if ev.title == "Substance crisis"]
    assert len(crises) == 1
    crisis = crises[0]
    assert crisis.category == "health"
    assert set(["substance", "crisis", "trauma"]).issubset(set(crisis.tags))
    assert crisis.impacts.get("vitality") == -3.0
    assert crisis.ripple_horizon == 4


def test_therapy_event_reduces_severity() -> None:
    """A therapy-tagged event in the same tick year should drop severity
    by 0.05.
    """
    ws = _solo_world(seed=41, starting_stress=0.0)
    prot = ws.protagonist()
    prot.substances.append(SubstanceHabit(
        substance="alcohol", severity=0.5, started_year=ws.current_year,
    ))
    # Therapy event already in the log this year — e.g. emitted by a
    # consequence/social agent earlier in the tick.
    ws.event_log.append(Event(
        year=ws.current_year,
        category="health",
        title="Started therapy",
        description="Began weekly sessions.",
        tags=["health", "therapy", "recovery"],
    ))
    agent = SubstanceAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    # Drift at stress=0 adds 0; therapy subtracts 0.05. 0.5 → 0.45.
    assert abs(prot.substances[0].severity - 0.45) < 1e-9
