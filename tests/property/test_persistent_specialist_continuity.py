"""Structured-world restart invariants; no Director-owned progress is required."""
import random

import pytest

from aetherweave.agents.education_agent import EducationAgent
from aetherweave.agents.stress import StressAgent
from aetherweave.models import ActionIntent, WorldState
from aetherweave.simulation.engine import create_initial_world, default_director


def roundtrip(world):
    return WorldState.model_validate_json(world.model_dump_json())


@pytest.mark.parametrize("seed", [42, 100, *range(20)])
def test_serialized_world_matches_retained_director(seed):
    retained = create_initial_world(seed)
    restarted = roundtrip(retained)
    director = default_director(retained)
    action = ActionIntent(category="family", description="Invest in family", intensity=1.0)
    for _ in range(24):
        r1 = director.run_year(action)
        r2 = default_director(restarted).run_year(action)
        assert r1.events == r2.events
        assert r1.death_occurred == r2.death_occurred
        assert retained.model_dump() == restarted.model_dump()
        if r1.death_occurred:
            break
        restarted = roundtrip(restarted)


def test_legacy_education_counts_only_recorded_attendance():
    world = create_initial_world(42)
    raw = world.model_dump(mode="json")
    p = raw["characters"][world.protagonist_id]
    p["birth_year"] = world.current_year - 22
    ed = p["education_record"]
    for key in ("college_enrolled", "graduate_enrolled", "college_years", "graduate_years"):
        del ed[key]
    ed["highest_degree"] = "Secondary"
    ed["years_attended"] = 17
    legacy = WorldState.model_validate(raw)
    events = EducationAgent().tick(legacy, legacy.current_year, lambda _: random.Random(7))
    assert legacy.protagonist().education_record.highest_degree == "Bachelor"
    assert any("Bachelor" in e.title for e in events)
    ed["years_attended"] = 15
    partial = WorldState.model_validate(raw)
    EducationAgent().tick(partial, partial.current_year, lambda _: random.Random(7))
    assert partial.protagonist().education_record.highest_degree == "Secondary"


def test_stress_streak_is_restart_safe_and_world_local():
    retained = create_initial_world(22)
    retained.protagonist().health.stress_load = 0.99
    restarted = roundtrip(retained)
    independent = create_initial_world(22)
    independent.protagonist().health.stress_load = 0.99
    agent = StressAgent()
    for i in range(3):
        year = retained.current_year+i
        a = agent.tick(retained, year, lambda _: random.Random(year))
        b = StressAgent().tick(restarted, year, lambda _: random.Random(year))
        assert a == b
        assert retained.protagonist() == restarted.protagonist()
        assert bool(a) == (i == 2)
        restarted = roundtrip(restarted)
    assert not agent.tick(independent, retained.current_year+2, lambda _: random.Random(5))


def test_legacy_stress_does_not_invent_unknown_streak():
    world = create_initial_world(22)
    raw = world.model_dump(mode="json")
    health = raw["characters"][world.protagonist_id]["health"]
    for key in ("stress_streak", "stress_last_year", "stress_last_break_year"):
        del health[key]
    health["stress_load"] = 0.99
    loaded = WorldState.model_validate(raw)
    assert not StressAgent().tick(loaded, loaded.current_year, lambda _: random.Random(5))
    assert loaded.protagonist().health.stress_streak == 1


def test_memory_semantic_index_cannot_leak_previous_world():
    from aetherweave.agents.memory import MemoryAgent
    from aetherweave.models.state import Memory

    a = create_initial_world(42)
    b = create_initial_world(42)
    a.protagonist().memories = [Memory(year=2000, text="World A", tags=["alpha"])]
    b.protagonist().memories = [Memory(year=2000, text="World B", tags=["beta"])]
    agent = MemoryAgent()
    assert list(agent.semantic(a)) == ["alpha"]
    assert list(agent.semantic(b)) == ["beta"]
    assert list(agent.semantic(a)) == ["alpha"]
