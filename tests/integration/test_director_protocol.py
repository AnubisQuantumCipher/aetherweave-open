"""Phase 2 integration: Director agent protocol + registry.

Verifies that a Director with a no-op agent registered produces the
same world stat shape as the unregistered case and still runs to
completion. This pins the backward-compat boundary so later phases
that move chunks of core_rules_tick into agents can't silently
break callers that still construct `Director(world)` with no agents.
"""
from __future__ import annotations

import pytest

from aetherweave.agents import AgentBase, LifeAgent
from aetherweave.models import ActionIntent, Event, WorldState
from aetherweave.simulation import Director, create_initial_world, default_director


class NoopAgent(AgentBase):
    name = "noop"

    def tick(self, world: WorldState, year: int, rng_factory) -> list[Event]:
        # Touch rng_factory to confirm the Director provides a usable closure.
        _ = rng_factory("health")
        return []


@pytest.mark.integration
def test_director_runs_without_agents() -> None:
    ws = create_initial_world(seed=1729)
    director = Director(ws)
    assert director.agents == []
    res = director.run_year()
    assert res.year == 2000
    assert "vitality" in res.deltas


@pytest.mark.integration
def test_director_register_unregister_noop() -> None:
    ws = create_initial_world(seed=1729)
    director = Director(ws)
    agent = NoopAgent()
    director.register(agent)
    assert len(director.agents) == 1
    director.unregister(agent)
    assert director.agents == []
    # unregistering twice is a no-op
    director.unregister(agent)


@pytest.mark.integration
def test_noop_agent_preserves_world_stat_shape() -> None:
    # Run identical seeds: one with no agents, one with a NoopAgent. The
    # final stat shape (vitality, current_year, character ids) must match
    # exactly because NoopAgent contributes zero events.
    ws_a = create_initial_world(seed=4242)
    ws_b = create_initial_world(seed=4242)

    director_a = Director(ws_a)
    director_b = Director(ws_b)
    director_b.register(NoopAgent())

    res_a = director_a.run_year()
    res_b = director_b.run_year()

    assert res_a.year == res_b.year
    assert res_a.deltas.get("vitality") == res_b.deltas.get("vitality")
    assert ws_a.current_year == ws_b.current_year
    assert set(ws_a.characters.keys()) == set(ws_b.characters.keys())


@pytest.mark.integration
def test_agent_emitted_event_flows_into_log() -> None:
    """An agent that emits an event must see it land in the YearResult
    AND in ws.event_log — the same path as curator-picked events."""

    class CareerNudgeAgent(AgentBase):
        name = "career_nudge"

        def tick(self, world: WorldState, year: int, rng_factory) -> list[Event]:
            return [
                Event(
                    year=year,
                    category="career",
                    title="Side project",
                    description="A small side project nudges human capital up.",
                    impacts={"human_capital": 1.0},
                )
            ]

    ws = create_initial_world(seed=99)
    director = Director(ws)
    director.register(CareerNudgeAgent())
    log_before = len(ws.event_log)
    res = director.run_year()
    titles = [ev.title for ev in res.events]
    assert "Side project" in titles
    assert len(ws.event_log) >= log_before + 1


@pytest.mark.integration
def test_player_action_is_durable_event_and_memory() -> None:
    """Player actions are authored story, not transient UI text.

    The TUI smoke path showed custom actions advancing the year and changing
    stats while leaving no event_log or protagonist memory entry. Pin the
    default Director contract because MemoryAgent mirrors world.event_log.
    The check covers both literal ``custom`` actions and freeform text that
    the parser may classify as a different action category.
    """
    ws = create_initial_world(seed=7)
    director = default_director(ws)

    res = director.run_year(ActionIntent(
        category="custom",
        description="start a cult",
        intensity=1.0,
    ))

    decision_events = [
        ev for ev in res.events
        if ev.category == "decision" and "start a cult" in ev.description
    ]
    assert decision_events, f"custom action missing from YearResult.events: {res.events!r}"
    assert decision_events[0] in ws.event_log
    assert any("start a cult" in memory.text for memory in ws.protagonist().memories)

    res = director.run_year(ActionIntent(
        category="move",
        description="move to Antarctica",
        intensity=1.2,
    ))

    decision_events = [
        ev for ev in res.events
        if ev.category == "decision" and "move to Antarctica" in ev.description
    ]
    assert decision_events, f"freeform action missing from YearResult.events: {res.events!r}"
    assert decision_events[0] in ws.event_log
    assert any("move to Antarctica" in memory.text for memory in ws.protagonist().memories)


@pytest.mark.integration
def test_noop_agent_satisfies_protocol() -> None:
    # runtime_checkable structural check — NoopAgent must satisfy LifeAgent.
    assert isinstance(NoopAgent(), LifeAgent)
