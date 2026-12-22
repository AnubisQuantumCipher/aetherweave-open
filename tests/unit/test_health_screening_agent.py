"""HealthScreeningAgent unit tests.

Covers the four core invariants:
  - No screening fires before the age-40 floor.
  - Conscientious protagonists screen more often than average across
    a long run.
  - Low-vitality screenings produce early-diagnosis events at a
    measurable rate.
  - Same seed + same world → identical screening event stream.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.health_screening_agent import HealthScreeningAgent
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector | None = None,
    birth_year: int = 1960,
    current_year: int = 2000,
    vitality: float = 80.0,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=traits or TraitVector(),
    )
    prot.health.vitality = vitality
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_no_screening_before_age_40() -> None:
    """Across the entire under-40 window, the agent never emits."""
    # Birth 1980, simulate ages 0..39 across many seeds — none should fire.
    agent = HealthScreeningAgent()
    for seed in range(1, 6):
        ws = _solo_world(seed=seed, birth_year=1980, current_year=1980)
        for age in range(0, 40):
            year = 1980 + age
            events = agent.tick(ws, year, _rng_factory(ws, year))
            assert events == [], f"unexpected screening at age {age} (seed {seed})"


def test_conscientious_protagonist_screens_more_often() -> None:
    """Across many seeds, the +conscientiousness cohort accumulates strictly
    more screening events than the -conscientiousness cohort.

    Averaging across seeds is the honest way to assert a probabilistic
    relationship — a single-seed comparison can swing on RNG luck.
    """
    hi_total = 0
    lo_total = 0
    for seed in range(1, 21):
        agent_hi = HealthScreeningAgent()
        agent_lo = HealthScreeningAgent()
        ws_hi = _solo_world(
            seed=seed,
            traits=TraitVector(conscientiousness=2.0),
            birth_year=1940,
            current_year=1985,
        )
        ws_lo = _solo_world(
            seed=seed,
            traits=TraitVector(conscientiousness=-2.0),
            birth_year=1940,
            current_year=1985,
        )
        for offset in range(30):
            year = 1985 + offset
            hi_total += len(agent_hi.tick(ws_hi, year, _rng_factory(ws_hi, year)))
            lo_total += len(agent_lo.tick(ws_lo, year, _rng_factory(ws_lo, year)))

    # Expected rates: +2.0 cons → 0.36/yr, -2.0 cons → 0.04/yr. Over 20
    # seeds * 30 ticks (600 trials each side) we expect ~216 vs ~24.
    # Gate at a generous 2x ratio so a quiet seed doesn't trip the suite.
    assert hi_total > 2 * lo_total
    assert hi_total >= 100


def test_low_vitality_screening_flags_early_diagnosis() -> None:
    """When vitality < 50, screenings have a nonzero rate of early-diagnosis
    events with the 'early_catch' tag.
    """
    agent = HealthScreeningAgent()
    # High conscientiousness so screenings actually fire often; low vitality
    # so the early-diagnosis branch is the one that triggers.
    diagnosis_hits = 0
    screenings_total = 0
    for seed in range(1, 12):
        ws = _solo_world(
            seed=seed,
            traits=TraitVector(conscientiousness=2.0),
            birth_year=1940,
            current_year=1985,
            vitality=35.0,
        )
        for offset in range(30):
            year = 1985 + offset
            events = agent.tick(ws, year, _rng_factory(ws, year))
            screenings_total += len(events)
            for ev in events:
                if "early_catch" in ev.tags:
                    diagnosis_hits += 1
                    assert ev.title.startswith("Early diagnosis:")
                    assert ev.category == "health"
                    assert "diagnosis" in ev.tags
                    assert "screening" in ev.tags
                    assert ev.ripple_horizon == 2

    assert screenings_total > 0
    # 30% of screenings should be diagnoses; across 11 seeds * 30 years
    # there's plenty of mass for at least a handful to land.
    assert diagnosis_hits >= 3


def test_determinism_same_seed_same_event_stream() -> None:
    """Two HealthScreeningAgent runs over identical worlds produce
    byte-identical event streams.
    """
    agent_a = HealthScreeningAgent()
    agent_b = HealthScreeningAgent()
    ws_a = _solo_world(seed=7, traits=TraitVector(conscientiousness=1.0), birth_year=1955, current_year=2000, vitality=45.0)
    ws_b = _solo_world(seed=7, traits=TraitVector(conscientiousness=1.0), birth_year=1955, current_year=2000, vitality=45.0)

    stream_a: list[tuple[int, str, tuple[str, ...]]] = []
    stream_b: list[tuple[int, str, tuple[str, ...]]] = []
    for offset in range(25):
        year = 2000 + offset
        for ev in agent_a.tick(ws_a, year, _rng_factory(ws_a, year)):
            stream_a.append((ev.year, ev.title, tuple(ev.tags)))
        for ev in agent_b.tick(ws_b, year, _rng_factory(ws_b, year)):
            stream_b.append((ev.year, ev.title, tuple(ev.tags)))

    assert stream_a == stream_b
    # Sanity: the window should produce *some* screenings; otherwise the
    # determinism check is vacuous.
    assert len(stream_a) >= 3
