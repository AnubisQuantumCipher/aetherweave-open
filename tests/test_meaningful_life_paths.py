"""Observable, persisted and directed annual agency; no forced future."""
from aetherweave.models import Occupation, WorldState, ActionIntent
from aetherweave.simulation import create_initial_world, default_director
from aetherweave.simulation import life_paths
from aetherweave.simulation.year_plan import describe, run
from aetherweave.simulation.annual_choices import contact_candidates
from aetherweave.models.family import FamilyTree
import pytest


def world_at(seed, age):
    w = create_initial_world(seed)
    for _ in range(age-5):
        if default_director(w).run_year().death_occurred:
            raise RuntimeError("Fixture expired")
    return w


def test_each_plan_is_offered_grounded_and_observed():
    w = world_at(42, 18)
    desc = describe(w)
    old = w.model_dump_json()
    offers = {x["id"] for x in desc["choices"]}
    assert {"education_study", "education_work", "financial_focus", "family_time", "health_focus"} <= offers
    assert describe(w) == desc and w.model_dump_json() == old
    _, receipt = run(w, "education_study")
    evidence = receipt["path_evidence"]
    e = w.event_log[evidence["event_index"]]
    assert e.actor_id == w.protagonist_id and e.year == receipt["year"]
    assert evidence["observed"]["education_years"] == 1.0
    assert evidence["plan_id"] == "education_study"
    assert life_paths.history(w)["recent"][0] == evidence
    restored = WorldState.model_validate_json(w.model_dump_json())
    assert life_paths.history(restored) == life_paths.history(w)


@pytest.mark.parametrize("seed", [0, 5, 42, 100])
def test_matched_education_choices_change_degree_and_survive_restart(seed):
    start = world_at(seed, 18)
    study, work = [WorldState.model_validate_json(start.model_dump_json()) for _ in range(2)]
    for _ in range(4):
        run(study,"education_study")
        run(work,"education_work")
        study = WorldState.model_validate_json(study.model_dump_json())
        work = WorldState.model_validate_json(work.model_dump_json())
    default_director(study).run_year()
    default_director(work).run_year()
    assert study.protagonist().education_record.highest_degree == "Bachelor"
    assert work.protagonist().education_record.highest_degree == "Secondary"
    assert study.protagonist().education_record.college_years == 4
    assert work.protagonist().education_record.college_years == 0
    assert study.protagonist().education_record.years_attended >= work.protagonist().education_record.years_attended+4
    # Grad school eligibility must be an actual degree, not a claimed title.
    assert any(c["id"]=="education_study" for c in describe(study)["choices"])
    assert not any(c["id"]=="education_study" for c in describe(work)["choices"])


def test_targeted_family_bond_creates_source_linked_memory_without_time_spoof():
    w = create_initial_world(42)
    choice = next(c for c in describe(w)["choices"] if c["id"].startswith("bond:") and
                  c["target_id"].startswith("mother_of_"))
    target = choice["target_id"]
    prior = w.current_year
    base = w.model_copy(deep=True)
    default_director(base).run_year()
    _, receipt = run(w,choice["id"])
    event = w.event_log[receipt["path_evidence"]["event_index"]]
    assert event.involved == [target] and event.actor_id == w.protagonist_id
    assert w.current_year == prior + 1
    assert w.graph.get(target,w.protagonist_id).trust >= base.graph.get(target,base.protagonist_id).trust
    assert any(f"event_index:{receipt['path_evidence']['event_index']}" in m.tags
               and "annual_contact" in m.tags for m in w.characters[target].memories)
    assert not any("annual_contact" in m.tags for m in base.characters[target].memories)
    before = w.model_dump_json()
    with pytest.raises(ValueError):
        run(w,"bond:invented")
    assert w.model_dump_json() == before


def test_family_time_has_actual_contacts_and_observed_evidence():
    w = create_initial_world(42)
    _, receipt = run(w,"family_time")
    event = w.event_log[receipt["path_evidence"]["event_index"]]
    assert event.involved and w.protagonist_id not in event.involved
    assert "Spent time with" in event.description


def test_budgeting_and_health_tradeoffs_tangible_over_multiple_years():
    source = world_at(5, 30)
    p=source.protagonist()
    p.career.current_occupation=Occupation(title="Engineer",sector="tech",income=60000.,income_unit="usd")
    p.finances.set_cents("liquid_savings", 100_000); p.finances.set_cents("debt_principal", 200_000)
    p.health.stress_load=.55;p.health.vitality=70.;p.health.mental_stability=70.
    budget, health = [WorldState.model_validate_json(source.model_dump_json()) for _ in range(2)]
    for _ in range(3):
        run(budget,"financial_focus")
        run(health,"health_focus")
        budget=WorldState.model_validate_json(budget.model_dump_json())
        health=WorldState.model_validate_json(health.model_dump_json())
    b,h=budget.protagonist(),health.protagonist()
    assert b.finances.liquid_savings > h.finances.liquid_savings
    assert h.health.stress_load < b.health.stress_load
    assert h.health.vitality >= b.health.vitality
    assert len(life_paths.history(budget)["recent"]) == 3
    assert len(life_paths.history(health)["recent"]) == 3


def test_legacy_unmeasured_history_does_not_invent_effects():
    world = create_initial_world(42)
    assert life_paths.history(world)["recent"]==[]
    default_director(world).run_year(ActionIntent(category="family",description="Spend time"))
    assert life_paths.history(world)["recent"][0]["plan_id"] is None


def test_real_succession_preserves_ancestor_evidence_separately():
    from aetherweave.simulation.engine import continue_as_child, living_children_of_protagonist
    w = create_initial_world(5)
    old_actor = w.protagonist_id
    for _ in range(105):
        result = default_director(w).run_year(ActionIntent(category="family",description="Invest in family",intensity=1.0))
        if result.death_occurred:
            break
    assert w.protagonist().death_year is not None
    children = living_children_of_protagonist(w)
    assert children, "Seed requires a real, legitimate heir"
    prior_receipts = life_paths.history(w)["recent"]
    assert prior_receipts and all(e["actor_id"] == old_actor for e in prior_receipts)
    heir = continue_as_child(w, children[0].id)
    resumed = WorldState.model_validate_json(heir.model_dump_json())
    path = life_paths.history(resumed)
    assert not path["recent"]
    assert path["ancestral_recent"] and all(e["actor_id"] == old_actor for e in path["ancestral_recent"])
    assert path["ancestral_recent"][0]["event_index"] == prior_receipts[0]["event_index"]
    run(resumed,"restore_balance")
    after = life_paths.history(WorldState.model_validate_json(resumed.model_dump_json()))
    assert after["recent"][0]["actor_id"] == resumed.protagonist_id
    assert after["ancestral_recent"] == path["ancestral_recent"]

def test_invalid_grad_enrollment_cannot_grant_degree():
    world = world_at(42, 18)
    for _ in range(4):
        run(world,"education_work")
    # A legacy corrupt or manually authored enrollment flag is not proof
    # of a completed undergraduate degree.
    p=world.protagonist()
    p.education_record.graduate_enrolled=True
    p.education_record.graduate_years=4
    assert "education_study" not in {c["id"] for c in describe(world)["choices"]}
    default_director(world).run_year(ActionIntent(category="education_study",description="Attempt ineligible study"))
    assert world.protagonist().education_record.highest_degree=="Secondary"
    world.current_year=world.protagonist().birth_year+26
    world.protagonist().education_record.graduate_enrolled=True
    default_director(world).run_year()
    assert world.protagonist().education_record.highest_degree=="Secondary"
