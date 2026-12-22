"""Unit tests for the habituation ledger (synthesis #8)."""
from __future__ import annotations

import random

from aetherweave.agents.habituation_agent import (
    HabituationAgent,
    dominant_habituation,
    is_shadow_axis,
)
from aetherweave.models import Character, Event, WorldState


def _factory(ws):
    from aetherweave.utils.rng import make_rng
    return lambda c: make_rng(ws.seed, ws.current_year, c)


def _world(seed=1, year=2020):
    prot = Character(id="p", name="P", birth_year=1990, is_protagonist=True)
    return WorldState(seed=seed, current_year=year, protagonist_id="p", characters={"p": prot})


def _emit(ws, *tags):
    ws.event_log.append(Event(
        year=ws.current_year, category="chaos", title="x", description="x", tags=list(tags), actor_id=ws.protagonist_id,
    ))


def test_kind_deeds_increment_kindness() -> None:
    ws = _world()
    prot = ws.protagonist()
    _emit(ws, "charity")
    _emit(ws, "volunteer")
    _emit(ws, "rescue")
    HabituationAgent().tick(ws, ws.current_year, _factory(ws))
    assert prot.habituation.get("kindness") == 3


def test_cruel_deeds_increment_cruelty_and_violence() -> None:
    ws = _world()
    prot = ws.protagonist()
    _emit(ws, "murder", "crime", "trauma")  # murder is both cruelty + violence
    HabituationAgent().tick(ws, ws.current_year, _factory(ws))
    assert prot.habituation.get("cruelty") == 1
    assert prot.habituation.get("violence") == 1


def test_ledger_counts_deeds_not_intent() -> None:
    """The ledger reads what HAPPENED (event tags), independent of any
    authored 'intent'. A 'charity' event tagged on a fraudster still counts
    as a kind deed; a blackmail counts as cruelty + deceit regardless of
    how it was framed."""
    ws = _world()
    prot = ws.protagonist()
    _emit(ws, "blackmail")  # cruelty + deceit
    HabituationAgent().tick(ws, ws.current_year, _factory(ws))
    assert prot.habituation.get("cruelty") == 1
    assert prot.habituation.get("deceit") == 1


def test_only_current_year_events_count() -> None:
    ws = _world(year=2020)
    prot = ws.protagonist()
    ws.event_log.append(Event(year=2010, category="chaos", title="old", description="x", tags=["charity"]))
    HabituationAgent().tick(ws, 2020, _factory(ws))
    assert prot.habituation.get("kindness", 0) == 0


def test_ledger_accumulates_across_years() -> None:
    ws = _world(year=2020)
    prot = ws.protagonist()
    agent = HabituationAgent()
    for yr in range(2020, 2025):
        ws.current_year = yr
        _emit(ws, "skill_milestone")  # diligence
        agent.tick(ws, yr, _factory(ws))
    assert prot.habituation.get("diligence") == 5


def test_no_events_no_mutation() -> None:
    ws = _world()
    prot = ws.protagonist()
    HabituationAgent().tick(ws, ws.current_year, _factory(ws))
    assert prot.habituation == {}


def test_dominant_habituation() -> None:
    assert dominant_habituation({}) == ("none", 0)
    assert dominant_habituation({"kindness": 3, "cruelty": 7}) == ("cruelty", 7)
    # Tie broken by axis-name order (deterministic).
    axis, count = dominant_habituation({"cruelty": 4, "courage": 4})
    assert count == 4
    assert axis == "courage"  # 'courage' < 'cruelty' alphabetically


def test_shadow_axis_classification() -> None:
    assert is_shadow_axis("cruelty")
    assert is_shadow_axis("violence")
    assert is_shadow_axis("deceit")
    assert not is_shadow_axis("kindness")
    assert not is_shadow_axis("diligence")


def test_determinism() -> None:
    def run():
        ws = _world(seed=7)
        prot = ws.protagonist()
        agent = HabituationAgent()
        for yr in range(2020, 2030):
            ws.current_year = yr
            _emit(ws, "promo")
            _emit(ws, "charity")
            agent.tick(ws, yr, _factory(ws))
        return dict(prot.habituation)
    assert run() == run()


def test_deeds_do_not_attribute_npc_or_unknown_actor() -> None:
    ws = _world()
    for actor in (None, "npc"):
        ws.event_log.append(Event(year=2020, category="chaos", title="x", description="x",
                                  actor_id=actor, involved=["p"], tags=["blackmail", "fraud"]))
    _emit(ws, "charity")
    HabituationAgent().tick(ws, 2020, _factory(ws))
    assert ws.protagonist().habituation == {"kindness": 1}
