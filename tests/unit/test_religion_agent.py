"""ReligionAgent unit tests.

Validates the once-per-life faith choice + per-tick resilience model:
  - Catalog loads and contains at least 6 entries.
  - The age-18 choice fires exactly once per protagonist.
  - A religious protagonist gains the +mental_stability / -stress bumps
    on every subsequent tick; a secular protagonist's health is left
    untouched (apart from the no-event tick contract).
  - Two ReligionAgents driven against identical worlds + seeds produce
    identical religion_ids and identical event streams (determinism).
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.religion_agent import (
    ReligionAgent,
    load_religion_catalog,
)
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    birth_year: int = 1980,
    current_year: int = 1998,
    starting_mental: float = 80.0,
    starting_stress: float = 0.5,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=TraitVector(),
    )
    prot.health.mental_stability = starting_mental
    prot.health.stress_load = starting_stress
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_catalog_loads_with_minimum_entries() -> None:
    catalog = load_religion_catalog()
    assert len(catalog) >= 6
    # All entries are well-formed Religion models with non-empty ids.
    ids = {r.id for r in catalog}
    assert len(ids) == len(catalog)  # no duplicates
    for rel in catalog:
        assert rel.id
        assert rel.name
        assert 0.0 <= rel.devotion_required <= 1.0


def test_choice_fires_once_at_age_18() -> None:
    """The agent must roll exactly once per protagonist.

    Drive several pre-18 ticks (no choice should land), then age 18
    (choice happens), then several post-18 ticks (choice must not
    re-roll). Whether the pick is secular or religious is irrelevant —
    what matters is the persisted religion_choice_made guard.
    """
    ws = _solo_world(seed=11, birth_year=1980)
    agent = ReligionAgent()

    # Pre-18: agent shouldn't set religion_id and shouldn't mark choice made.
    for year in range(1995, 1998):
        agent.tick(ws, year, _rng_factory(ws, year))
    assert not ws.protagonist().religion_choice_made

    # Year 1998 = age 18 -> choice fires.
    agent.tick(ws, 1998, _rng_factory(ws, 1998))
    assert ws.protagonist().religion_choice_made
    locked_religion = ws.protagonist().religion_id

    # Subsequent ticks must NOT re-roll the choice — religion_id stays
    # whatever the age-18 roll produced (could be None for secular).
    for year in range(1999, 2005):
        agent.tick(ws, year, _rng_factory(ws, year))
    assert ws.protagonist().religion_id == locked_religion


def test_religious_protagonist_gets_resilience_bump() -> None:
    """A protagonist with religion_id set should see mental_stability rise
    and stress_load fall on each post-choice tick, by the contracted
    deltas (+0.005 / -0.005)."""
    ws = _solo_world(seed=22, starting_mental=50.0, starting_stress=0.5)
    prot = ws.protagonist()
    # Force a religion to bypass the 50/50 secular path; we're testing
    # the bump arm, not the choice arm.
    prot.religion_id = "catholicism"

    agent = ReligionAgent()
    # Run 10 post-18 ticks (age 18+, agent skips the choice gate because
    # we pre-set religion_id and we tick years where age != 18 anyway).
    for offset in range(10):
        year = ws.current_year + 1 + offset  # age 19..28
        agent.tick(ws, year, _rng_factory(ws, year))

    final_mental = ws.protagonist().health.mental_stability
    final_stress = ws.protagonist().health.stress_load
    # 10 ticks * +0.005 = +0.05 on mental_stability (starting 50.0).
    assert final_mental > 50.0
    assert abs(final_mental - 50.05) < 1e-6
    # 10 ticks * -0.005 = -0.05 on stress_load (starting 0.5).
    assert final_stress < 0.5
    assert abs(final_stress - 0.45) < 1e-6


def test_secular_protagonist_skips_resilience_bump() -> None:
    """A protagonist whose age-18 roll lands secular has religion_id=None
    and must NOT receive the per-tick resilience bump. This is the
    inverse contract — guards against an accidental "always apply" path.
    """
    ws = _solo_world(seed=33, starting_mental=50.0, starting_stress=0.5)
    prot = ws.protagonist()
    prot.religion_id = None  # explicit secular

    agent = ReligionAgent()
    # Mark choice as already-made so the choice branch can't accidentally
    # flip religion_id on us during the run.
    prot.religion_choice_made = True
    for offset in range(10):
        year = ws.current_year + 1 + offset
        agent.tick(ws, year, _rng_factory(ws, year))

    assert ws.protagonist().health.mental_stability == 50.0
    assert ws.protagonist().health.stress_load == 0.5


def test_determinism_same_seed_same_outcome() -> None:
    """Two fresh ReligionAgents driven against identical worlds + seeds
    must reach the same religion_id and emit the same number of events
    across a multi-year run. This is the rng_factory("religion")
    contract: every random draw is reproducible from (seed, year).
    """
    ws_a = _solo_world(seed=999, birth_year=1980, current_year=1998)
    ws_b = _solo_world(seed=999, birth_year=1980, current_year=1998)
    agent_a = ReligionAgent()
    agent_b = ReligionAgent()

    events_a: list[str] = []
    events_b: list[str] = []
    # Tick from age 18 through 60 so the observance roll has enough years
    # to expose any divergence between the two streams.
    for year in range(1998, 2041):
        for ev in agent_a.tick(ws_a, year, _rng_factory(ws_a, year)):
            events_a.append(f"{ev.year}:{ev.title}")
        for ev in agent_b.tick(ws_b, year, _rng_factory(ws_b, year)):
            events_b.append(f"{ev.year}:{ev.title}")

    assert ws_a.protagonist().religion_id == ws_b.protagonist().religion_id
    assert events_a == events_b
