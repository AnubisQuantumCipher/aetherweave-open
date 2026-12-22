"""Fault injection against the actual Director and its event stream."""
import pytest

from aetherweave.models import ActionIntent, Event
from aetherweave.simulation import Director, create_initial_world, default_director, year_plan
from aetherweave.simulation.engine import TurnAbortedError


class PartialMutation:
    name = "fault_injection"

    def tick(self, world, year, rng_factory):
        world.protagonist().finances.liquid_savings = 98765.0
        world.event_log.append(Event(year=year, category="world", title="uncommitted", description="synthetic"))
        raise ValueError("synthetic late failure")


def test_failed_turn_preserves_original_state_and_emits_nothing():
    world = create_initial_world(42)
    director = default_director(world)
    before = world.model_dump_json()
    captured = []
    director.event_stream.subscribe(captured.append)
    director.register(PartialMutation())
    with pytest.raises(TurnAbortedError, match="fault_injection"):
        director.run_year(None)
    assert world.model_dump_json() == before
    assert not captured
    with pytest.raises(TurnAbortedError, match="rebuild"):
        director.run_year(None)
    assert world.model_dump_json() == before
    clean = default_director(world)
    result = clean.run_year(None)
    assert world.current_year == result.year + 1


class InvalidEvents:
    name = "invalid_events"

    def tick(self, world, year, rng_factory):
        return [object()]


def test_invalid_agent_output_aborts_before_commit():
    world = create_initial_world(42)
    before = world.model_dump_json()
    director = Director(world, agents=[InvalidEvents()])
    with pytest.raises(TurnAbortedError, match="invalid events"):
        director.run_year()
    assert world.model_dump_json() == before


class AltersHistory:
    name = "alters_history"

    def tick(self, world, year, rng_factory):
        world.event_log.clear()
        return []


def test_invalid_history_transition_aborts():
    world = create_initial_world(42)
    world.event_log.append(Event(year=world.current_year, category="world", title="prior", description="recorded"))
    before = world.model_dump_json()
    director = Director(world, agents=[AltersHistory()])
    with pytest.raises(TurnAbortedError, match="altered history"):
        director.run_year()
    assert world.model_dump_json() == before


def test_subscribers_observe_only_committed_year():
    world = create_initial_world(42)
    director = default_director(world)
    before = world.current_year
    observed = []
    director.event_stream.subscribe(lambda e: observed.append((world.current_year, e.title)))
    result = director.run_year(ActionIntent(category="family", description="Spend time", intensity=1.0))
    assert result.year == before
    assert observed and all(year == before + 1 for year, _ in observed)


def test_plan_preintervention_rolled_back_when_turn_fails(monkeypatch):
    world = create_initial_world(42)
    before = world.model_dump_json()
    def broken(staged):
        director = default_director(staged)
        director.register(PartialMutation())
        return director
    monkeypatch.setattr(year_plan, "default_director", broken)
    chosen = year_plan.describe(world)["choices"][0]["id"]
    with pytest.raises(TurnAbortedError):
        year_plan.run(world, chosen)
    assert world.model_dump_json() == before

def test_fault_during_narration_aborts_all_prior_changes():
    class BrokenNarrator:
        def narrate_with_llm(self, **kw):
            kw["world"].protagonist().finances.liquid_savings = 12345.0
            raise RuntimeError("synthetic narrator interruption")
    world = create_initial_world(42)
    before = world.model_dump_json()
    director = default_director(world)
    director.weaver = BrokenNarrator()
    observed = []
    director.event_stream.subscribe(observed.append)
    with pytest.raises(TurnAbortedError, match="no simulation changes committed"):
        director.run_year(None)
    assert world.model_dump_json() == before
    assert not observed


def test_receipt_event_mutation_does_not_rewrite_persisted_history():
    world = create_initial_world(42)
    director = default_director(world)
    result = director.run_year(ActionIntent(category="family", description="Record this", intensity=1.0))
    before = world.model_dump_json()
    assert result.events
    result.events[0].title = "mutated receipt"
    assert world.model_dump_json() == before
