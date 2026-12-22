"""Storyteller unit tests.

Validates the three pluggable pacing presets:
  - CassandraClassic escalates intensity_bias under high stress + long
    quiet streaks vs. a baseline low-stress quiet-streak-just-fired world.
  - PhoebeChillax samples a low mean over 50 simulated years (spikes are
    rare ~1-in-8).
  - RandyRandom is deterministic per seed: identical RNG factory inputs
    yield identical bias dicts.
  - Each storyteller drives a 30-year default-director sim without
    crashing and produces a non-empty event log.
"""
from __future__ import annotations

import statistics

from aetherweave.agents import (
    CassandraClassic,
    PhoebeChillax,
    RandyRandom,
    Storyteller,
)
from aetherweave.agents.base import RngFactory
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.simulation import Director, create_initial_world, default_director
from aetherweave.utils.rng import make_rng


def _rng_factory(seed: int, year: int) -> RngFactory:
    return lambda cat: make_rng(seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    stress: float = 0.30,
    performance: float = 0.50,
    mood: float = 0.0,
    current_year: int = 2000,
    birth_year: int = 1980,
) -> WorldState:
    """Minimal world for tension-assessment tests."""
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=TraitVector(),
    )
    prot.health.stress_load = stress
    prot.career.performance_score = performance
    return WorldState(
        seed=seed,
        current_year=current_year,
        world_econ_mood=mood,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _push_high_intensity_event(ws: WorldState, year: int) -> None:
    ws.event_log.append(Event(
        year=year,
        category="career",
        title="Big beat",
        description="A loud event.",
        tags=["high_intensity"],
    ))


def test_protocol_membership() -> None:
    assert isinstance(CassandraClassic(), Storyteller)
    assert isinstance(PhoebeChillax(), Storyteller)
    assert isinstance(RandyRandom(), Storyteller)


def test_cassandra_intensity_rises_under_stress_and_quiet_streak() -> None:
    """Cassandra at high stress + long quiet streak returns higher
    intensity than at low stress + recent high-intensity event."""
    cassandra = CassandraClassic()

    calm = _solo_world(seed=11, stress=0.10)
    _push_high_intensity_event(calm, year=1999)  # one year ago
    calm_bias = cassandra.assess_tension(calm, year=2000)

    pressured = _solo_world(seed=11, stress=0.85)
    # No high-intensity event in the log → quiet streak hits the cap.
    pressured_bias = cassandra.assess_tension(pressured, year=2000)

    assert pressured_bias["intensity_bias"] > calm_bias["intensity_bias"]
    assert 0.5 <= calm_bias["intensity_bias"] <= 1.5
    assert 0.5 <= pressured_bias["intensity_bias"] <= 1.5


def test_cassandra_bias_dict_shape() -> None:
    """Bias dict must carry the three contracted keys with correct types/ranges."""
    cassandra = CassandraClassic()
    ws = _solo_world(seed=42, stress=0.5, performance=0.7, mood=0.3)
    bias = cassandra.assess_tension(ws, year=2005)
    assert set(bias.keys()) >= {"valence_bias", "intensity_bias", "want_major_beat"}
    assert -1.0 <= bias["valence_bias"] <= 1.0
    assert 0.5 <= bias["intensity_bias"] <= 1.5
    assert isinstance(bias["want_major_beat"], bool)


def test_phoebe_mean_intensity_low_over_50_years() -> None:
    """Phoebe's mean intensity across 50 years should sit well below
    Cassandra's bias ceiling because spikes are rare (~1-in-8)."""
    phoebe = PhoebeChillax()
    ws = _solo_world(seed=7, stress=0.5, performance=0.7, mood=0.4)
    samples = [
        phoebe.assess_tension(ws, year=2000 + i)["intensity_bias"]
        for i in range(50)
    ]
    mean = statistics.mean(samples)
    # Low default (0.75) dominates; ~1-in-8 spike at 1.45 nudges mean up.
    # Expected mean ~ 0.83. Pin a generous upper bound.
    assert mean < 1.0
    assert min(samples) >= 0.5
    assert max(samples) <= 1.5


def test_phoebe_spikes_periodically() -> None:
    """At least one of the 50 years should hit the spike intensity."""
    phoebe = PhoebeChillax()
    ws = _solo_world(seed=7)
    spikes = [
        phoebe.assess_tension(ws, year=2000 + i)["want_major_beat"]
        for i in range(50)
    ]
    assert any(spikes)
    # Not every year is a spike — Phoebe is chill.
    assert not all(spikes)


def test_randy_is_deterministic_per_seed() -> None:
    """Two RandyRandom instances bound to identical rng_factories at the
    same (seed, year) produce identical bias dicts."""
    ws = _solo_world(seed=2024)
    factory_a = _rng_factory(ws.seed, year=2010)
    factory_b = _rng_factory(ws.seed, year=2010)

    randy_a = RandyRandom()
    randy_a.set_rng_factory(factory_a)
    bias_a = randy_a.assess_tension(ws, year=2010)

    randy_b = RandyRandom()
    randy_b.set_rng_factory(factory_b)
    bias_b = randy_b.assess_tension(ws, year=2010)

    assert bias_a == bias_b


def test_randy_diverges_across_seeds() -> None:
    """Different seeds must yield different bias dicts (statistically)."""
    ws1 = _solo_world(seed=1)
    ws2 = _solo_world(seed=2)
    biases: list[tuple[float, float]] = []
    for ws in (ws1, ws2):
        randy = RandyRandom()
        randy.set_rng_factory(_rng_factory(ws.seed, year=2010))
        b = randy.assess_tension(ws, year=2010)
        biases.append((b["valence_bias"], b["intensity_bias"]))
    assert biases[0] != biases[1]


def test_randy_without_factory_still_deterministic() -> None:
    """Unbound RandyRandom falls back to a (seed ^ year) RNG so the
    contract still produces a stable dict — guards against accidental
    non-determinism if the Director ever forgets to bind the factory."""
    ws = _solo_world(seed=99)
    randy_a = RandyRandom()
    randy_b = RandyRandom()
    bias_a = randy_a.assess_tension(ws, year=2007)
    bias_b = randy_b.assess_tension(ws, year=2007)
    assert bias_a == bias_b


def test_cassandra_drives_30_year_sim() -> None:
    ws = create_initial_world(seed=515)
    director = Director(ws, storyteller=CassandraClassic())
    last_year = None
    for _ in range(30):
        res = director.run_year()
        last_year = res.year
        if res.death_occurred:
            break
    assert last_year is not None
    # Storyteller bias gets written every tick.
    assert ws.storyteller_bias != {}


def test_phoebe_drives_30_year_sim() -> None:
    ws = create_initial_world(seed=515)
    director = Director(ws, storyteller=PhoebeChillax())
    for _ in range(30):
        res = director.run_year()
        if res.death_occurred:
            break
    assert ws.storyteller_bias != {}


def test_randy_drives_30_year_sim() -> None:
    ws = create_initial_world(seed=515)
    director = Director(ws, storyteller=RandyRandom())
    for _ in range(30):
        res = director.run_year()
        if res.death_occurred:
            break
    assert ws.storyteller_bias != {}


def test_default_director_uses_cassandra_by_default(monkeypatch) -> None:
    monkeypatch.delenv("AETHERWEAVE_STORYTELLER", raising=False)
    ws = create_initial_world(seed=8)
    director = default_director(ws)
    assert isinstance(director.storyteller, CassandraClassic)


def test_default_director_env_phoebe(monkeypatch) -> None:
    monkeypatch.setenv("AETHERWEAVE_STORYTELLER", "phoebe")
    ws = create_initial_world(seed=8)
    director = default_director(ws)
    assert isinstance(director.storyteller, PhoebeChillax)


def test_default_director_env_randy(monkeypatch) -> None:
    monkeypatch.setenv("AETHERWEAVE_STORYTELLER", "randy")
    ws = create_initial_world(seed=8)
    director = default_director(ws)
    assert isinstance(director.storyteller, RandyRandom)


def test_default_director_env_garbage_falls_back_to_cassandra(monkeypatch) -> None:
    monkeypatch.setenv("AETHERWEAVE_STORYTELLER", "not-a-real-storyteller")
    ws = create_initial_world(seed=8)
    director = default_director(ws)
    assert isinstance(director.storyteller, CassandraClassic)


def test_curator_bias_neutral_when_storyteller_absent() -> None:
    """With no storyteller, ws.storyteller_bias is reset to {} each tick
    and EventCuratorAgent behaves identically to its legacy pick path."""
    ws = create_initial_world(seed=123)
    director = Director(ws)
    director.run_year()
    assert ws.storyteller_bias == {}


def test_curator_bias_dict_set_after_tick() -> None:
    """When a storyteller IS present, the bias dict is populated and
    survives the tick (Director writes it before fan-out)."""
    ws = create_initial_world(seed=123)
    director = Director(ws, storyteller=CassandraClassic())
    director.run_year()
    assert "intensity_bias" in ws.storyteller_bias
    assert "valence_bias" in ws.storyteller_bias
