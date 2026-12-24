"""Real-play defects reproduced with synthetic, never personal, worlds."""
import importlib
from pathlib import Path
from contextlib import contextmanager

import pytest
from aetherweave.simulation.engine import create_initial_world
from aetherweave.simulation import conversational, year_plan, living_relationships, relationship_journey, shared_ambitions

def adult_fixture():
    w = create_initial_world(42)
    # Controlled age fixture; no historical replay or user save is modified.
    w.current_year = w.protagonist().birth_year + 24
    return w

def test_actual_contact_age_and_exact_eligibility_reason():
    w = adult_fixture()
    target = next(c["id"] for c in living_relationships.contacts(w) if c["id"].startswith("friend_"))
    w.characters[target].birth_year = w.current_year - 10
    before = w.model_dump_json()
    contact = next(c for c in living_relationships.contacts(w) if c["id"] == target)
    assert contact["age"] == 10
    scene = conversational.contact_brief(w, 81, target)
    assert scene["age"] == 10
    assert "10 years old" in scene["invitation_blocker"]
    assert "10 years old" in scene["shared_goal_participant_blocker"]
    assert relationship_journey.invitation_blocker(w, target)
    assert shared_ambitions.participant_blocker(w, target)
    with pytest.raises(ValueError):
        relationship_journey.preview(w, target, "invite_date")
    assert w.model_dump_json() == before

def test_contextual_shortlists_are_actual_distinct_and_focus_specific():
    w = adult_fixture()
    w.protagonist().health.stress_load = 0.70
    before = w.model_dump_json()
    all_plans = {c["id"]: c for c in year_plan.describe(w)["choices"]}
    voice = conversational.voice_plan(w, 81)
    assert voice["choices"][0]["id"] == "restore_balance"
    assert voice["total_choices"] == len(all_plans) > 4
    for focus, expected in [("finances","financial_focus"), ("health","restore_balance"), ("career","career_push")]:
        view = conversational.voice_plan(w,81,focus=focus)
        assert expected in [c["id"] for c in view["choices"]]
        assert all(c == all_plans[c["id"]] for c in view["choices"])
        assert view["all_plans_tool"] == "year_plan"
    with pytest.raises(ValueError):
        conversational.voice_plan(w,81,focus="invented")
    assert conversational.voice_plan(w,81,blocked=True,focus="health")["choices"] == []
    assert w.model_dump_json() == before

def test_local_status_and_recap_cannot_offer_legacy_menu(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root/"integrations/chatgpt"))
    server = importlib.import_module("server")
    from continuity import Session
    from decisions import _card
    state = Session(world=adult_fixture(), revision=81)
    @contextmanager
    def read_only_session(*,write=False):
        assert not write
        yield state
    monkeypatch.setattr(server,"_session",read_only_session)
    before = state.model_dump_json()
    assert _card(state)["choices"] # Historical compatibility still exists internally.
    card = server.show_life_card()
    assert card["choices"] == []
    assert card["next_year"]["commit_tool"] == "play_planned_year"
    recap = server.recap_life()
    assert recap["options"] == []
    assert recap["next_year"]["all_plans_tool"] == "year_plan"
    assert server.voice_plan(focus="finances")["choices"][0]["id"] == "financial_focus"
    assert _card(state)["choices"]
    assert state.model_dump_json() == before
    monkeypatch.setenv("AETHERWEAVE_MCP_LEGACY_CARD", "1")
    assert server.show_life_card() == _card(state)
    assert server.recap_life()["options"] == _card(state)["choices"]
    assert state.model_dump_json() == before
