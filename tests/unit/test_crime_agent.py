"""CrimeAgent unit tests.

Validates the probabilistic-crime slice:
  - Low-conscientiousness protagonists offend at a materially higher
    rate than high-conscientiousness ones across a 30-tick sweep.
  - A caught crime appends a CrimeRecord with ``caught=True`` to
    ``criminal_history`` and emits a chaos/arrest Event.
  - The YAML catalog loads without raising and yields validated entries.
  - The same seed produces the same crime trajectory (determinism).
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.crime_agent import CrimeAgent, load_crime_catalog
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector,
    fulfillment: float = 0.0,
    current_year: int = 2010,
    birth_year: int = 1985,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=traits,
    )
    prot.reputation.fulfillment = fulfillment
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _sweep_crimes(traits: TraitVector, *, seeds: range, ticks: int = 30) -> int:
    """Run a ``ticks``-year sweep across several seeds and return the
    total number of CrimeRecords appended. Aggregates over seeds so the
    test isn't hostage to a single unlucky stream.
    """
    total = 0
    for seed in seeds:
        ws = _solo_world(seed, traits=traits, fulfillment=-0.6)
        agent = CrimeAgent()
        for offset in range(ticks):
            year = ws.current_year + offset
            agent.tick(ws, year, _rng_factory(ws, year))
        total += len(ws.protagonist().criminal_history)
    return total


def test_low_conscientiousness_offends_more_often() -> None:
    """Low-cons should produce strictly more incidents than high-cons
    across the same seed range — the trait gate is the dominant signal.
    """
    seeds = range(40)
    low = _sweep_crimes(TraitVector(conscientiousness=-2.0), seeds=seeds)
    high = _sweep_crimes(TraitVector(conscientiousness=2.0), seeds=seeds)
    assert low > high
    assert low >= 3, f"expected at least a few crimes in 40x30 low-cons sweep, got {low}"


def test_caught_crime_appends_record_and_emits_arrest_event() -> None:
    """Drive the crime gate to fire with high probability and confirm a
    caught record is appended + an arrest Event is emitted with the
    correct category/tags/ripple_horizon.
    """
    saw_caught = False
    for seed in range(60):
        ws = _solo_world(
            seed,
            traits=TraitVector(conscientiousness=-2.0),
            fulfillment=-1.0,
        )
        agent = CrimeAgent()
        for offset in range(60):
            year = ws.current_year + offset
            events = agent.tick(ws, year, _rng_factory(ws, year))
            arrest_events = [
                ev for ev in events
                if ev.category == "chaos" and "arrest" in ev.tags
            ]
            if arrest_events:
                ev = arrest_events[0]
                assert ev.ripple_horizon == 6
                assert "crime" in ev.tags
                history = ws.protagonist().criminal_history
                assert any(rec.caught for rec in history)
                saw_caught = True
                break
        if saw_caught:
            break
    assert saw_caught, "expected at least one caught crime across the sweep"


def test_catalog_loads_without_raising() -> None:
    """The default YAML must parse + validate every entry."""
    catalog = load_crime_catalog()
    assert len(catalog) >= 10
    ids = {entry.id for entry in catalog}
    assert len(ids) == len(catalog), "duplicate ids in crime catalog"
    for entry in catalog:
        assert 0.0 <= entry.severity <= 1.0
        assert 0.0 <= entry.caught_p <= 1.0
        assert entry.age_min <= entry.age_max
        assert entry.sentence_years >= 0


def test_determinism_same_seed_same_trajectory() -> None:
    """Two CrimeAgents on identical worlds + seeds must produce identical
    criminal histories after the same sweep.
    """
    traits = TraitVector(conscientiousness=-1.5)
    ws_a = _solo_world(seed=4242, traits=traits, fulfillment=-0.5)
    ws_b = _solo_world(seed=4242, traits=traits, fulfillment=-0.5)
    agent_a = CrimeAgent()
    agent_b = CrimeAgent()
    for offset in range(40):
        year = ws_a.current_year + offset
        agent_a.tick(ws_a, year, _rng_factory(ws_a, year))
        agent_b.tick(ws_b, year, _rng_factory(ws_b, year))
    hist_a = ws_a.protagonist().criminal_history
    hist_b = ws_b.protagonist().criminal_history
    assert len(hist_a) == len(hist_b)
    for ra, rb in zip(hist_a, hist_b):
        assert ra.year == rb.year
        assert ra.kind == rb.kind
        assert ra.severity == rb.severity
        assert ra.caught == rb.caught
        assert ra.sentence_years == rb.sentence_years
