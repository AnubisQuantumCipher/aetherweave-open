"""BiologyAgent unit tests.

Validates:
  - Fresh tick on a young world runs without crashing.
  - Logistic chronic risk eventually fires for an elderly, high-stress
    profile (probabilistic — we use a wide horizon + multiple seeds).
  - When BiologyAgent is registered on a Director, the engine's inline
    biology slice is skipped (otherwise health would compound twice).
"""
from __future__ import annotations

from aetherweave.agents import BiologyAgent
from aetherweave.models import (
    Character,
    Condition,
    HealthState,
    TraitVector,
    WorldState,
)
from aetherweave.simulation import Director, create_initial_world
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def test_biology_agent_ticks_on_fresh_world() -> None:
    """Smoke: a freshly created world ticks without raising."""
    ws = create_initial_world(seed=1729)
    agent = BiologyAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    # A 5-year-old in their first tick almost never triggers a chronic;
    # the contract is just "no crash" and "list[Event]".
    assert isinstance(events, list)


def test_biology_agent_diagnoses_chronic_when_stressed_and_old() -> None:
    """An elderly, chronically stressed protagonist with genetic risk
    should pick up at least one chronic diagnosis within 25 years across
    a small seed sweep. Probabilistic — we don't pin the exact year.
    """
    diagnosed_any = False
    for seed in range(10):
        prot_id = f"prot_{seed}"
        prot = Character(
            id=prot_id,
            name="Test",
            birth_year=1900,
            is_protagonist=True,
            traits=TraitVector(),
            health=HealthState(
                vitality=70.0,
                stress_load=0.85,
                genetic_risks={"cardio": 0.8, "metabolic": 0.6},
            ),
        )
        ws = WorldState(
            seed=seed,
            current_year=1965,  # age 65
            protagonist_id=prot_id,
            characters={prot_id: prot},
        )
        agent = BiologyAgent()
        for offset in range(25):
            year = ws.current_year + offset
            events = agent.tick(ws, year, _rng_factory(ws, year))
            if any(ev.title.startswith("Diagnosed") for ev in events):
                diagnosed_any = True
                break
        if diagnosed_any:
            break
    assert diagnosed_any, "expected at least one chronic diagnosis in 250 stressed-elderly years"


def test_biology_agent_does_not_double_diagnose_same_condition() -> None:
    """The suppression branch in _maybe_diagnose_chronic prevents two
    'hypertension' entries from stacking."""
    prot_id = "prot_dup"
    prot = Character(
        id=prot_id,
        name="Dup",
        birth_year=1900,
        is_protagonist=True,
        traits=TraitVector(),
        health=HealthState(
            stress_load=0.9,
            genetic_risks={"cardio": 1.0},
            chronic_conditions=[
                Condition(name="hypertension", severity=0.3, onset_year=1950)
            ],
        ),
    )
    ws = WorldState(
        seed=42,
        current_year=1980,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )
    agent = BiologyAgent()
    # Tick 30 years; the same-name guard means hypertension count stays at 1
    # even if cardio is the weighted pick.
    for offset in range(30):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    hypertension = [c for c in prot.health.chronic_conditions if c.name == "hypertension"]
    assert len(hypertension) == 1


def test_director_skips_inline_biology_when_agent_registered() -> None:
    """Two Directors at the same seed: one with BiologyAgent, one
    without. The agent-driven director must NOT have a double-applied
    health tick. We assert the agent path doesn't end up with strictly
    *more* negative vitality drift than the inline path would have alone.
    """
    ws_a = create_initial_world(seed=7777)
    ws_b = create_initial_world(seed=7777)
    da = Director(ws_a)  # inline path
    db = Director(ws_b, agents=[BiologyAgent()])  # agent path
    for _ in range(8):
        da.run_year()
        db.run_year()
    # Equality isn't required (the BiologyAgent adds chronic_risk logistic
    # variance), but the agent path must not have applied the health
    # rule twice — which would have driven vitality measurably lower.
    # A 4-vitality-unit guard is loose enough to absorb the new logistic
    # draws but tight enough to catch a true double-apply (~6+ units).
    delta = ws_a.protagonist().health.vitality - ws_b.protagonist().health.vitality
    assert abs(delta) < 4.0, (
        f"vitality drift too large: inline={ws_a.protagonist().health.vitality:.1f} "
        f"agent={ws_b.protagonist().health.vitality:.1f}"
    )
