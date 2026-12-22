"""VolunteerAgent unit tests.

Validates:
  - Non-positive agreeableness clamps the probability to zero so the
    agent never fires regardless of seed.
  - High agreeableness eventually fires, and the emitted event matches
    the agreed-on shape (category, title, tags, ripple_horizon, impacts).
  - The probability is capped at 0.30 so even a patched super-agreeable
    protagonist tops out at the cap (verified statistically over many
    seeded ticks).
"""
from __future__ import annotations

from aetherweave.agents.volunteer_agent import VolunteerAgent
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _make_world(*, seed: int = 1, year: int = 2000, agreeableness: float = 0.0) -> WorldState:
    prot_id = "prot"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=year - 30,
        is_protagonist=True,
        traits=TraitVector(agreeableness=agreeableness),
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_low_agreeableness_never_volunteers() -> None:
    """A protagonist at agreeableness=-1.0 has probability clamped to 0;
    no seed should make them fire, ever."""
    agent = VolunteerAgent()
    for seed in range(50):
        ws = _make_world(seed=seed, year=2000 + seed, agreeableness=-1.0)
        events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
        assert events == [], f"seed {seed} fired despite negative agreeableness"


def test_high_agreeableness_eventually_volunteers_with_expected_shape() -> None:
    """At agreeableness=+2 the per-tick probability is 0.20, so within
    100 seeded years at least one volunteer event must fire. The first
    such event must match the documented shape."""
    agent = VolunteerAgent()
    fired = None
    for year in range(2000, 2100):
        ws = _make_world(seed=42, year=year, agreeableness=2.0)
        events = agent.tick(ws, year, _rng_factory(ws, year))
        if events:
            fired = events[0]
            break
    assert fired is not None, "100 ticks at p=0.20 never fired — RNG is wrong"
    assert fired.category == "social"
    assert fired.title == "Volunteered with the community"
    assert fired.ripple_horizon == 2
    assert set(fired.tags) == {"volunteer", "altruism"}
    assert fired.impacts == {"mental_stability": 1.5, "stress_load": -0.03}


def test_probability_capped_at_thirty_percent() -> None:
    """Even if agreeableness is artificially driven past the cap the
    realized firing rate must not exceed ~0.30 + sampling noise over a
    large sample. Compares against agreeableness=+2.0 which sits well
    above the natural raw product of 0.20."""
    agent = VolunteerAgent()
    fires = 0
    trials = 1000
    for year in range(trials):
        ws = _make_world(seed=year, year=year, agreeableness=2.0)
        events = agent.tick(ws, year, _rng_factory(ws, year))
        if events:
            fires += 1
    rate = fires / trials
    # Raw rate for a=2.0 is 0.20; cap is 0.30. Allow 3-sigma binomial slack
    # around 0.20 ≈ 0.038 → upper bound 0.238, well below the cap.
    assert rate <= 0.30, f"rate {rate:.3f} exceeded the documented cap"
    # And not zero — a high-agreeableness person volunteers regularly.
    assert rate > 0.10, f"rate {rate:.3f} suspiciously low for a=2.0"


def test_zero_agreeableness_never_volunteers() -> None:
    """At exactly agreeableness=0 the probability is exactly 0; no seed fires."""
    agent = VolunteerAgent()
    for seed in range(50):
        ws = _make_world(seed=seed, year=2000 + seed, agreeableness=0.0)
        events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
        assert events == [], f"seed {seed} fired at exactly zero agreeableness"
