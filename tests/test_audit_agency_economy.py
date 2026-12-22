"""Behavioral tests for independent audit findings five and six."""
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.models import ActionIntent
from aetherweave.agents.finances_agent import FinancesAgent
from aetherweave.models.career import Occupation, CareerEvent
from aetherweave.utils.rng import make_rng


def branch(world, category):
    child = world.model_copy(deep=True)
    default_director(child).run_year(ActionIntent(category=category, description=category))
    return child


def test_same_world_choices_have_distinct_health_relationship_career_results():
    for seed in range(16):
        world = create_initial_world(seed)
        family = branch(world, "family")
        social = branch(world, "social")
        health = branch(world, "health")
        career = branch(world, "career")
        assert family.graph != social.graph
        assert family.protagonist().health != health.protagonist().health
        assert family.protagonist().career != career.protagonist().career
        assert branch(world, "health").model_dump() == health.model_dump()


def test_no_earned_wage_or_savings_minted_for_children():
    for seed in range(16):
        child = branch(create_initial_world(seed), "family").protagonist()
        assert child.finances.annual_income == 0
        assert child.finances.work_experience_years == 0


def test_expenses_and_debt_are_real_and_income_follows_occupation():
    world = create_initial_world(42)
    p = world.protagonist()
    world.current_year = p.birth_year + 30
    p.finances.liquid_savings = 2000
    p.career.current_occupation = None
    rng = lambda kind: make_rng(world.seed, world.current_year, kind)
    events = FinancesAgent().tick(world, world.current_year, rng)
    assert p.finances.annual_income == 0
    assert p.finances.liquid_savings == 0
    assert p.finances.debt_principal == 12_000
    assert any("hardship" in event.tags for event in events)
    p.career.current_occupation = Occupation(title="engineer", sector="tech", income=60_000.0)
    FinancesAgent().tick(world, world.current_year, rng)
    assert p.finances.annual_income == 60_000
    assert 0 < p.finances.debt_principal < 12_000
    assert p.finances.liquid_savings == 0


def test_existing_normalized_occupation_income_is_not_treated_as_sixty_dollars():
    world = create_initial_world(42)
    person = world.protagonist()
    world.current_year = person.birth_year + 30
    person.career.current_occupation = Occupation(title="developer", sector="tech", income=60.0)
    person.career.history.append(CareerEvent(year=world.current_year-1, kind="hire", title="developer", notes="entry-level into tech"))
    FinancesAgent().tick(world, world.current_year, lambda k: make_rng(world.seed, world.current_year, k))
    assert person.finances.annual_income == 60_000.0
    assert person.career.current_occupation.income == 60.0
    assert person.finances.liquid_savings > 0


def test_explicit_and_unattributed_low_wage_remains_dollars():
    for unit in (None, "usd"):
        world = create_initial_world(42)
        person = world.protagonist()
        world.current_year = person.birth_year + 30
        person.career.current_occupation = Occupation(title="manual low-earning job", sector="service", income=2500., income_unit=unit)
        FinancesAgent().tick(world, world.current_year, lambda k: make_rng(world.seed, world.current_year, k))
        assert person.finances.annual_income == 2500.0
