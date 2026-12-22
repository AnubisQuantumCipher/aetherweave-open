"""Player-visible outcomes, attribution, and old saves from the v0.5.0 playtest."""

import random

from aetherweave.agents.narrative_weaver import _chapter_event_clause
from aetherweave.agents.wedding_agent import WeddingAgent
from aetherweave.exporters.memoir import _render_memoir
from aetherweave.models import ActionIntent, Event
from aetherweave.simulation.engine import create_initial_world, default_director


def test_career_focus_has_a_cost_and_a_visible_payoff():
    world = create_initial_world(42)
    director = default_director(world)
    for _ in range(15):
        director.run_year()
    comparison = world.model_copy(deep=True)
    result = director.run_year(ActionIntent(category="career", description="Focus on career"))
    default_director(comparison).run_year()
    assert world.protagonist().career.human_capital > comparison.protagonist().career.human_capital
    assert world.protagonist().health.stress_load > comparison.protagonist().health.stress_load
    assert "Career focus: career capital +1.0, stress +2 points." in result.narrative


def test_background_marriage_does_not_grant_player_a_ceremony():
    world = create_initial_world(42)
    world.event_log.append(Event(year=2000, category="social", title="An NPC married",
                                 description="An NPC married.", tags=["marriage", "third_party"]))
    agent = WeddingAgent()
    assert agent.tick(world, 2000, lambda _: random.Random(42)) == []
    world.event_log.append(Event(year=2000, category="family", title="Married",
                                 description="Alex Rivera marries Casey Lee.",
                                 involved=["casey"], tags=["marriage"]))
    events = agent.tick(world, 2000, lambda _: random.Random(42))
    assert len(events) == 1
    assert events[0].description.endswith("Alex Rivera marries Casey Lee.")
    assert events[0].involved == ["casey"]
    world.event_log.extend(events)
    assert agent.tick(world, 2000, lambda _: random.Random(42)) == []


def test_memoir_distinguishes_legacy_unknown_participants_and_prioritizes_events():
    world = create_initial_world(42)
    old_wedding = Event(year=2000, category="social", title="Wedding day",
                        description="The ceremony itself.")
    career = Event(year=2000, category="decision", title="Career decision",
                   description="Focus on career\nCareer capital rose.")
    world.event_log.extend([career, old_wedding])
    memoir = _render_memoir(world)
    assert "participants were not recorded in this save" in memoir
    assert "Focus on career Career capital rose." in memoir
    assert _chapter_event_clause([career, old_wedding]) == "The chapter turned on one event: Wedding day"
