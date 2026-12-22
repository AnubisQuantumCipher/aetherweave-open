"""Tests for the Gompertz mortality model + cause-of-death resolver."""
from __future__ import annotations

from aetherweave.models import (
    Character,
    Condition,
    HealthState,
    TraitVector,
    WorldState,
)
from aetherweave.simulation.engine import Director
from aetherweave.simulation.rules.mortality import (
    mortality_probability,
    resolve_cause,
)


def test_low_at_young():
    h = HealthState()
    assert mortality_probability(25, h) < 0.01


def test_high_at_old():
    h = HealthState(vitality=30.0, stress_load=0.9)
    assert mortality_probability(92, h) > 0.3


def test_resolve_cause_returns_str():
    cases = [
        (HealthState(), 5),
        (HealthState(), 20),
        (HealthState(stress_load=0.8), 50),
        (HealthState(mental_stability=30.0), 78),
        (HealthState(), 96),
        (
            HealthState(
                chronic_conditions=[Condition(name="lung cancer", severity=0.8, onset_year=2030)]
            ),
            60,
        ),
        (
            HealthState(
                chronic_conditions=[Condition(name="heart disease", severity=0.6, onset_year=2030)]
            ),
            70,
        ),
        (
            HealthState(
                chronic_conditions=[Condition(name="early stroke", severity=0.5, onset_year=2040)]
            ),
            55,
        ),
    ]
    for health, age in cases:
        cause = resolve_cause(health, age)
        assert isinstance(cause, str) and cause


def _simulate_one_life(seed: int, max_years: int = 130) -> int:
    """Run a single life from age 0 to death; return age at death."""
    prot_id = f"prot_{seed}"
    birth_year = 1900
    prot = Character(
        id=prot_id,
        name="Sim",
        birth_year=birth_year,
        is_protagonist=True,
        traits=TraitVector(),
    )
    ws = WorldState(
        seed=seed,
        current_year=birth_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )
    director = Director(ws)
    for _ in range(max_years):
        res = director.run_year()
        if res.death_occurred:
            return res.year - birth_year
    # Should never get here given clamp, but be defensive.
    return max_years


def test_lives_have_plausible_death_band():
    death_ages: list[int] = []
    for seed in range(30):
        death_ages.append(_simulate_one_life(seed))
    mean_age = sum(death_ages) / len(death_ages)
    assert 40 <= mean_age <= 105, f"mean death age {mean_age} outside plausible band"
