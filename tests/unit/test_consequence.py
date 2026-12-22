"""ConsequenceAgent unit tests.

Validates:
  - A high-valence event with ripple_horizon > 0 creates an entry in
    ``world.active_ripples`` after the tick that emits it.
  - After (horizon + 2) ticks the ripple has fully decayed and been
    pruned from ``world.active_ripples``.
  - The protagonist's ReputationVector mutates in a sign-correct way
    when a tagged event lands (e.g. 'promo' raises professional,
    'fire' lowers it).
  - The Director default_agents path runs end-to-end without raising
    and leaves ``active_ripples`` as a list (could be empty if RNG
    happened to fire no ripple-bearing events).
"""
from __future__ import annotations

from aetherweave.agents import ConsequenceAgent
from aetherweave.agents.base import RngFactory
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.simulation import (
    Director,
    create_initial_world,
    default_agents,
)
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(seed: int, current_year: int = 2000, birth_year: int = 1980) -> WorldState:
    """Minimal world with just a protagonist — no relationship graph
    noise so the consequence math is easy to read in assertions.
    """
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_consequence_registers_ripple_on_high_valence_event() -> None:
    """A 'promo'-tagged career event with ripple_horizon=3 should leave
    exactly one ripple entry after a single ConsequenceAgent tick.
    """
    ws = _solo_world(seed=1)
    # Pre-stage the event in the event_log as if a prior agent emitted it
    # this tick. ConsequenceAgent reads world.event_log filtered by year.
    promo = Event(
        year=ws.current_year,
        category="career",
        title="Promoted in tech",
        description="A solid year pays off.",
        impacts={"performance_score": 0.04},
        tags=["promo", "career", "tech"],
        ripple_horizon=3,
    )
    ws.event_log.append(promo)

    agent = ConsequenceAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    assert len(ws.active_ripples) == 1
    ripple = ws.active_ripples[0]
    assert ripple["origin_year"] == ws.current_year
    assert ripple["horizon"] == 3
    assert ripple["kind"] == "career"
    assert ripple["valence"] > 0.0  # promo is positive-valence
    # Just registered this tick — aging happens on the next tick.
    assert ripple["decayed"] == 0


def test_consequence_ripple_decays_and_is_pruned() -> None:
    """A ripple with horizon=2 should survive at most 2 follow-up ticks
    after the originating one, then be dropped.
    """
    ws = _solo_world(seed=2)
    trauma = Event(
        year=ws.current_year,
        category="health",
        title="Diagnosed: something serious",
        description="A diagnosis with downstream weight.",
        impacts={},
        tags=["diagnosis", "trauma"],
        ripple_horizon=2,
    )
    ws.event_log.append(trauma)

    agent = ConsequenceAgent()
    # Tick 0 (origin year): only registers; decayed starts at 0.
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert len(ws.active_ripples) == 1
    assert ws.active_ripples[0]["decayed"] == 0

    # Tick 1: apply + age — decayed advances to 1, still <= horizon.
    agent.tick(ws, ws.current_year + 1, _rng_factory(ws, ws.current_year + 1))
    assert len(ws.active_ripples) == 1
    assert ws.active_ripples[0]["decayed"] == 1

    # Tick 2: apply + age — decayed advances to 2 (== horizon, kept).
    agent.tick(ws, ws.current_year + 2, _rng_factory(ws, ws.current_year + 2))
    assert len(ws.active_ripples) == 1
    assert ws.active_ripples[0]["decayed"] == 2

    # Tick 3: age to 3 — exceeds horizon, gets pruned.
    agent.tick(ws, ws.current_year + 3, _rng_factory(ws, ws.current_year + 3))
    assert ws.active_ripples == []


def test_consequence_mutates_reputation_vector_on_tagged_event() -> None:
    """A 'promo' event must push reputation.professional UP; a 'fire'
    event must push it DOWN. Magnitude is small (per-event coef ~0.05)
    so we just check direction.
    """
    ws_promo = _solo_world(seed=3)
    ws_fire = _solo_world(seed=4)

    rep_promo_before = ws_promo.protagonist().reputation.professional
    rep_fire_before = ws_fire.protagonist().reputation.professional

    ws_promo.event_log.append(Event(
        year=ws_promo.current_year,
        category="career",
        title="Promoted in finance",
        description="Solid year.",
        tags=["promo", "career", "finance"],
        ripple_horizon=0,  # zero horizon — only the rep drift fires
    ))
    ws_fire.event_log.append(Event(
        year=ws_fire.current_year,
        category="career",
        title="Let go from tech",
        description="Performance-related.",
        tags=["fire", "career", "tech"],
        ripple_horizon=0,
    ))

    ConsequenceAgent().tick(
        ws_promo, ws_promo.current_year, _rng_factory(ws_promo, ws_promo.current_year)
    )
    ConsequenceAgent().tick(
        ws_fire, ws_fire.current_year, _rng_factory(ws_fire, ws_fire.current_year)
    )

    assert ws_promo.protagonist().reputation.professional > rep_promo_before
    assert ws_fire.protagonist().reputation.professional < rep_fire_before
    # ripple_horizon=0 → no ripple registered.
    assert ws_promo.active_ripples == []
    assert ws_fire.active_ripples == []


def test_consequence_skips_decision_category_regardless_of_horizon() -> None:
    """Decision events NEVER spawn ripples — the 283fe9a contract.

    Player-action decisions land with ripple_horizon=0 by construction;
    catalog entries that author a category=decision event with a
    non-zero horizon would otherwise leak a decision-kind ripple. The
    agent must categorically skip them. Reputation drift still fires.
    """
    ws = _solo_world(seed=42)
    rep_before = ws.protagonist().reputation.fulfillment
    ws.event_log.append(Event(
        year=ws.current_year,
        category="decision",
        title="Midlife reflection",
        description="A catalog-shaped decision with non-zero horizon.",
        tags=["decision", "identity", "growth"],
        ripple_horizon=6,
    ))

    ConsequenceAgent().tick(
        ws, ws.current_year, _rng_factory(ws, ws.current_year)
    )

    assert ws.active_ripples == [], (
        f"decision event leaked a ripple: {ws.active_ripples!r}"
    )
    # The reputation update path still runs (no observable change here
    # since "decision" doesn't map to a reputation axis by default —
    # we just assert no crash, no ripple).
    assert ws.protagonist().reputation.fulfillment == rep_before


def test_consequence_applies_ripple_effect_before_aging() -> None:
    """A ripple with horizon=3, valence>0, kind='career' should raise
    performance_score on subsequent ticks before fully decaying. We pin
    the direction (>= baseline) rather than an exact number because
    other consequences could shift it.
    """
    ws = _solo_world(seed=5)
    baseline_perf = ws.protagonist().career.performance_score

    ws.event_log.append(Event(
        year=ws.current_year,
        category="career",
        title="Promoted in academia",
        description="Earned recognition.",
        tags=["promo", "career"],
        ripple_horizon=4,
    ))

    agent = ConsequenceAgent()
    # Origin tick: registers (no effect yet since the ripple was created
    # *during* registration, after the apply step).
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    # Follow-up tick: the ripple now applies a small positive bump.
    agent.tick(ws, ws.current_year + 1, _rng_factory(ws, ws.current_year + 1))

    assert ws.protagonist().career.performance_score >= baseline_perf


def test_director_default_agents_runs_end_to_end_with_consequence() -> None:
    """The full Phase 2 default agent stack must run for 10 years without
    raising, and ``world.active_ripples`` must remain a list (Pydantic
    validate_assignment guards the type).
    """
    ws = create_initial_world(seed=1729)
    director = Director(ws, agents=default_agents())
    for _ in range(10):
        result = director.run_year()
        if result.death_occurred:
            break
    assert isinstance(ws.active_ripples, list)
    # All entries must carry the required ripple fields.
    for ripple in ws.active_ripples:
        for key in ("origin_year", "horizon", "kind", "valence", "decayed"):
            assert key in ripple, f"ripple missing key {key!r}: {ripple}"
