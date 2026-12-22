"""StressAgent unit tests.

Validates the CK3-style trait-congruence stress economy:
  - High-conscientiousness protagonist sees repeated promo (achievement-
    tagged) events drop their stress, because the events match the
    personality (positive congruence → negative stress delta).
  - Trauma-tagged events raise stress regardless of personality, with a
    neuroticism multiplier deepening the cost.
  - Three consecutive ticks above 0.8 emit a Mental break event and
    append a coping trait to ``Character.coping_traits``.
  - With no scanned events, stress_load mean-reverts toward 0.30.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.stress import StressAgent
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector,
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
        traits=traits,
    )
    prot.health.stress_load = starting_stress
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _emit_event(ws: WorldState, year: int, category: str, tags: list[str], title: str) -> None:
    ws.event_log.append(Event(
        year=year,
        category=category,  # type: ignore[arg-type]
        title=title,
        description=f"{title} in {year}",
        tags=tags,
    ))


def test_promo_events_lower_stress_for_high_conscientiousness() -> None:
    """Achievement-tagged events match high-cons personality, so the
    congruence is positive and stress drops by 0.01 per event each tick.
    """
    ws = _solo_world(
        seed=1,
        traits=TraitVector(conscientiousness=2.0),
        starting_stress=0.5,
    )
    agent = StressAgent()
    for offset in range(5):
        year = ws.current_year + offset
        _emit_event(ws, year, "career", ["career", "promo", "achievement"], f"Promo {offset}")
        agent.tick(ws, year, _rng_factory(ws, year))
    # 5 ticks at congruence=+1 → -0.05 cumulative. Starting at 0.5 → 0.45.
    assert ws.protagonist().health.stress_load < 0.5
    assert abs(ws.protagonist().health.stress_load - 0.45) < 1e-9


def test_trauma_events_raise_stress() -> None:
    """Trauma-tagged events always carry negative congruence; stress goes up.
    """
    ws = _solo_world(
        seed=2,
        traits=TraitVector(neuroticism=0.0),
        starting_stress=0.3,
    )
    agent = StressAgent()
    for offset in range(5):
        year = ws.current_year + offset
        _emit_event(ws, year, "family", ["family", "loss", "trauma"], f"Loss {offset}")
        agent.tick(ws, year, _rng_factory(ws, year))
    assert ws.protagonist().health.stress_load > 0.3


def test_mental_break_after_three_consecutive_high_stress_ticks() -> None:
    """Three ticks above 0.8 should emit a Mental break event and append a
    coping trait.
    """
    ws = _solo_world(
        seed=3,
        traits=TraitVector(neuroticism=2.0),
        starting_stress=0.79,
    )
    agent = StressAgent()
    break_events: list[Event] = []
    for offset in range(4):
        year = ws.current_year + offset
        # Trauma every tick keeps stress climbing above 0.8.
        _emit_event(ws, year, "family", ["family", "trauma"], f"Crisis {offset}")
        emitted = agent.tick(ws, year, _rng_factory(ws, year))
        break_events.extend(ev for ev in emitted if "mental_break" in ev.tags)

    assert len(break_events) >= 1
    assert break_events[0].category == "health"
    assert break_events[0].title == "Mental break"
    assert break_events[0].ripple_horizon == 2
    prot = ws.protagonist()
    assert len(prot.coping_traits) >= 1
    assert prot.coping_traits[0] in {"drunkard", "isolated", "workaholic"}


def test_mean_reversion_toward_baseline_with_no_events() -> None:
    """With no scanned events, stress should pull toward 0.30."""
    ws = _solo_world(
        seed=4,
        traits=TraitVector(),
        starting_stress=0.80,
    )
    agent = StressAgent()
    for offset in range(20):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    final = ws.protagonist().health.stress_load
    assert final < 0.80
    assert abs(final - 0.30) < 0.40
    # Now run from below baseline; stress should drift up toward 0.30.
    ws2 = _solo_world(
        seed=5,
        traits=TraitVector(),
        starting_stress=0.10,
    )
    agent2 = StressAgent()
    for offset in range(20):
        year = ws2.current_year + offset
        agent2.tick(ws2, year, _rng_factory(ws2, year))
    assert ws2.protagonist().health.stress_load > 0.10
