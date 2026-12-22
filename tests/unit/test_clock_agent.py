"""Unit tests for ClockAgent — visible countdowns (Citizen Sleeper)."""
from __future__ import annotations

from aetherweave.agents.clock_agent import ClockAgent, _borrowed_time_span
from aetherweave.models import Character, WorldState
from aetherweave.models.health import Condition


def _factory(ws):
    from aetherweave.utils.rng import make_rng
    return lambda c: make_rng(ws.seed, ws.current_year, c)


def _world(seed=1, year=2025):
    prot = Character(id="p", name="P", birth_year=1985, is_protagonist=True)
    return WorldState(seed=seed, current_year=year, protagonist_id="p", characters={"p": prot})


def _add_condition(prot, name, severity):
    prot.health.chronic_conditions = [
        *prot.health.chronic_conditions,
        Condition(name=name, severity=severity, onset_year=2025, chronic=True),
    ]


def test_severe_condition_spins_up_a_clock() -> None:
    w = _world()
    _add_condition(w.protagonist(), "autoimmune flare", 0.7)
    ClockAgent().tick(w, 2025, _factory(w))
    assert len(w.active_clocks) == 1
    c = w.active_clocks[0]
    assert c.name == "Borrowed Time"
    assert c.source == "chronic:autoimmune flare"
    # Span derived from severity, then ticked down one this year.
    assert c.current == _borrowed_time_span(0.7) - 1


def test_mild_condition_does_not_spin_a_clock() -> None:
    w = _world()
    _add_condition(w.protagonist(), "mild thing", 0.2)
    ClockAgent().tick(w, 2025, _factory(w))
    assert w.active_clocks == []


def test_clock_is_not_duplicated() -> None:
    w = _world()
    _add_condition(w.protagonist(), "cancer", 0.8)
    agent = ClockAgent()
    for yr in range(2025, 2030):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    # Still exactly one clock for that condition.
    assert len(w.active_clocks) == 1


def test_clock_announces_critical_once_then_resolves() -> None:
    w = _world()
    _add_condition(w.protagonist(), "grave", 0.9)  # span = ceil(0.1*16)+3 = 5
    agent = ClockAgent()
    crit_years, resolved_years = [], []
    for yr in range(2025, 2045):
        w.current_year = yr
        for e in agent.tick(w, yr, _factory(w)):
            if "clock_critical" in e.tags:
                crit_years.append(yr)
            if "clock_resolved" in e.tags:
                resolved_years.append(yr)
        if not w.active_clocks:
            break
    # Critical announced exactly once, before the single resolution.
    assert len(crit_years) == 1
    assert len(resolved_years) == 1
    assert crit_years[0] < resolved_years[0]
    # The clock is gone after resolving.
    assert w.active_clocks == []


def test_clock_defuses_when_condition_clears() -> None:
    w = _world()
    prot = w.protagonist()
    _add_condition(prot, "temporary", 0.7)
    agent = ClockAgent()
    agent.tick(w, 2025, _factory(w))
    assert len(w.active_clocks) == 1
    # The condition heals — clear it; the clock should defuse next tick.
    prot.health.chronic_conditions = []
    w.current_year = 2026
    events = agent.tick(w, 2026, _factory(w))
    assert w.active_clocks == []
    # Defuse is quiet — no resolution event.
    assert not any("clock_resolved" in e.tags for e in events)


def test_span_scales_inversely_with_severity() -> None:
    assert _borrowed_time_span(0.5) > _borrowed_time_span(0.9)
    assert _borrowed_time_span(0.9) >= 3  # floor


def test_no_conditions_no_clocks() -> None:
    w = _world()
    events = ClockAgent().tick(w, 2025, _factory(w))
    assert events == []
    assert w.active_clocks == []
