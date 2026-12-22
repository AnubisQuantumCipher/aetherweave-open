
import pytest

from aetherweave.models import Condition, CrimeRecord, WorldState
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation.year_plan import describe, run, MAX_CHOICES, MAX_SKILLS


def world_at(age):
    world = create_initial_world(42)
    for _ in range(age - 5):
        default_director(world).run_year()
    return world


def offered(world):
    return {choice["id"] for choice in describe(world)["choices"]}


def test_read_only_child_context_and_explicit_eligibility():
    world = world_at(5)
    before = world.model_dump_json()
    assert {"restore_balance", "family_time", "health_focus"} <= offered(world)
    assert all(x in {"restore_balance","family_time","health_focus","social_time"} or x.startswith("bond:") for x in offered(world))
    assert "education_study" not in offered(world) and "financial_focus" not in offered(world)
    assert describe(world) == describe(world)
    assert world.model_dump_json() == before
    with pytest.raises(ValueError):
        run(world, "career_push")
    with pytest.raises(ValueError):
        run(world, "learn:programming")
    assert world.model_dump_json() == before


def test_training_has_a_measurable_tradeoff_and_persists():
    world = world_at(10)
    baseline = world.model_copy(deep=True)
    focused = world.model_copy(deep=True)
    year = world.current_year
    skill = next(choice["skill"] for choice in describe(world)["choices"]
                 if choice["id"].startswith("practice:"))
    result, receipt = run(focused, f"practice:{skill}")
    default_director(baseline).run_year()
    assert focused.current_year == year + 1
    assert receipt["initial_stress_change"] == 0.04
    assert receipt["observed_skill_change"] > 0
    assert focused.protagonist().skills_ladder[skill].level > baseline.protagonist().skills_ladder[skill].level
    assert focused.protagonist().skills[skill] > baseline.protagonist().skills[skill]
    assert any(e.tags[:2] == ["player_action", "focused_practice"] and skill in e.description.lower()
               for e in result.events)
    restored = WorldState.model_validate_json(focused.model_dump_json())
    assert restored.protagonist().skills_ladder[skill].level == focused.protagonist().skills_ladder[skill].level
    replay = world.model_copy(deep=True)
    assert run(replay, f"practice:{skill}")[1] == receipt
    assert replay.model_dump_json() == focused.model_dump_json()


def test_learning_any_offered_catalog_skill_and_cap():
    world = world_at(10)
    choice = next(c for c in describe(world)["choices"] if c["id"].startswith("learn:"))
    skill = choice["skill"]
    assert skill not in world.protagonist().skills_ladder
    result, receipt = run(world, choice["id"])
    assert receipt["observed_skill_change"] > 0
    assert skill in world.protagonist().skills_ladder
    assert "learn:" + skill not in offered(world)
    assert len(offered(world)) <= MAX_CHOICES
    assert len(world.protagonist().skills_ladder) <= MAX_SKILLS


def test_rest_is_bounded_and_career_is_not_a_guaranteed_job():
    world = world_at(18)
    before = world.protagonist().health.stress_load = 0.04
    _, receipt = run(world, "restore_balance")
    assert receipt["initial_stress_change"] == -before
    assert world.protagonist().health.stress_load >= 0
    assert "career_push" in offered(world)
    _, receipt = run(world, "career_push")
    # observed annual career outcome is the actual canonical change, not a promised promotion.
    assert "observed_career_capital_change" in receipt


def test_no_bypassing_restrictions_or_arbitrary_text():
    world = world_at(18)
    world.protagonist().health.chronic_conditions.append(
        Condition(name="Test condition", severity=0.8, onset_year=world.current_year))
    assert "career_push" not in offered(world)
    assert not any(p.startswith(("practice:", "learn:")) for p in offered(world))
    before = world.model_dump_json()
    for invalid in ["invent a promotion", "", "X" * 81, True, "learn:magic"]:
        with pytest.raises(ValueError):
            run(world, invalid)
    assert world.model_dump_json() == before
    world.protagonist().death_year = world.current_year
    assert not offered(world)
    with pytest.raises(ValueError):
        run(world, "restore_balance")


def test_headless_revision_stale_and_receipt(tmp_path, monkeypatch):
    import importlib.util
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "integrations/chatgpt"))
    spec = importlib.util.spec_from_file_location("gameplay_headless", root / "integrations/sites/native/source/headless_api.py")
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    from continuity import Session
    token = api.current.set(Session())
    try:
        card = api.start_life(42)
        assert api.year_plan()["revision"] == card["revision"]
        plan = api.year_plan()
        payloads = api.current.get().payloads()
        with pytest.raises(ValueError):
            api.play_planned_year(card["revision"], "made-up")
        assert api.current.get().payloads() == payloads
        next_card = api.play_planned_year(card["revision"], "restore_balance")
        assert next_card["revision"] == card["revision"] + 1
        assert next_card["year"] == card["year"] + 1
        assert next_card["plan_receipt"]["plan_id"] == "restore_balance"
        after = api.current.get().payloads()
        with pytest.raises(ValueError):
            api.play_planned_year(card["revision"], "restore_balance")
        assert api.current.get().payloads() == after
    finally:
        api.current.reset(token)


def test_prison_status_cannot_train_or_career():
    world = world_at(18)
    world.protagonist().criminal_history.append(CrimeRecord(
        year=world.current_year, kind="test", caught=True, sentence_years=2))
    plan = describe(world)
    assert plan["status"] == "incarcerated"
    assert offered(world) == {"restore_balance", "family_time", "health_focus"}


def test_focused_practice_respects_normal_milestone_path():
    world = world_at(10)
    choice = next(c for c in describe(world)["choices"] if c["id"].startswith("practice:"))
    skill = choice["skill"]
    p = world.protagonist().skills_ladder[skill]
    p.level = 2.90
    world.protagonist().skills[skill] = p.level
    result, _ = run(world, choice["id"])
    crossings = [e for e in result.events if e.tags[:2] == ["skill_milestone", skill]]
    assert len(crossings) == 1
    assert crossings[0].title == f"Crossed {skill} skill 3"
    assert world.protagonist().skills_ladder[skill].level >= 3
    result, _ = run(world, choice["id"])
    assert not [e for e in result.events if e.title == f"Crossed {skill} skill 3"]


def test_new_skill_cap_and_all_catalog_choices_available_before_cap():
    world = world_at(10)
    from aetherweave.agents.skill_ladder_agent import load_skills_catalog
    from aetherweave.models import SkillProgress
    ids = {entry.id for entry in load_skills_catalog()}
    assert all("learn:" + skill in offered(world) for skill in ids - set(world.protagonist().skills_ladder))
    for skill in sorted(ids - set(world.protagonist().skills_ladder)):
        if len(world.protagonist().skills_ladder) >= MAX_SKILLS:
            break
        world.protagonist().skills_ladder[skill] = SkillProgress(skill=skill)
    assert not any(p.startswith("learn:") for p in offered(world))


def test_new_ladder_preserves_legacy_skill_level():
    world = world_at(10)
    choice = next(c for c in describe(world)["choices"] if c["id"].startswith("learn:"))
    skill = choice["skill"]
    world.protagonist().skills[skill] = 3.0
    _, receipt = run(world, choice["id"])
    assert world.protagonist().skills_ladder[skill].level > 3.0
    assert 0.0 < receipt["observed_skill_change"] < 1.0
