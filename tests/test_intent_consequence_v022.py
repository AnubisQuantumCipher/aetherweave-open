"""Synthetic fixtures; no private lives or external account state."""
import pytest
from aetherweave.simulation import conversational, year_plan, living_relationships
from aetherweave.simulation.engine import create_initial_world


def adult_world():
    w = create_initial_world(42)
    w.current_year = w.protagonist().birth_year + 24
    w.protagonist().health.stress_load = .70
    return w


def test_compound_goal_compares_actual_offers_and_without_promise():
    w = adult_world()
    before = w.model_dump_json()
    x = conversational.voice_plan(w, 81, objective="home_savings", constraint="protect_stress")
    assert [c["id"] for c in x["choices"]][:2] == ["financial_focus", "restore_balance"]
    assert x["constraint_guaranteed"] is False
    assert x["comparison"][0]["serves_objective"] and not x["comparison"][0]["addresses_constraint"]
    assert x["comparison"][1]["addresses_constraint"] and not x["comparison"][1]["serves_objective"]
    assert x["current"]["stress"] == .70
    assert x["suggested_discussion"]["plan_id"] == "restore_balance"
    assert all(c in year_plan.describe(w)["choices"] for c in x["choices"])
    assert "not a recorded home purchase" in x["spoken_summary"]
    assert w.model_dump_json() == before


def test_recovers_measured_receipt_after_ordinary_commit_and_reload():
    w = create_initial_world(42)
    x = conversational.voice_plan(w, 1, objective="wellbeing", constraint="protect_stress")
    chosen = x["choices"][0]["id"]
    _, receipt = year_plan.run(w, chosen)
    restored = type(w).model_validate_json(w.model_dump_json())
    y = conversational.voice_plan(restored, 2, objective="wellbeing", constraint="protect_stress")
    assert y["last_outcome"] == receipt["path_evidence"]
    assert y["last_outcome"]["event_index"] < len(w.event_log)
    assert y["last_outcome"]["actor_id"] == w.protagonist_id


def test_contact_disambiguation_and_minor_blockers():
    w = adult_world()
    contacts = living_relationships.contacts(w)
    a, b = contacts[:2]
    w.characters[a["id"]].name = "Sasha Example"
    w.characters[b["id"]].name = "Sasha Adult"
    w.characters[a["id"]].birth_year = w.current_year - 10
    w.characters[b["id"]].birth_year = w.current_year - 30
    saved = w.model_dump_json()
    x = conversational.voice_plan(w, 81, objective="dating", contact_name="Sasha")
    assert x["choices"] == [] and x["next_tool"] is None and len(x["contact_matches"]) == 2
    for objective in ("dating", "shared_home"):
        x = conversational.voice_plan(w, 81, objective=objective, contact_name="Sasha Example")
        assert x["contact"]["target_id"] == a["id"] and x["contact"]["age"] == 10
        assert "10 years old" in x["blocker"] and not x["choices"] and x["next_tool"] is None
    x = conversational.voice_plan(w, 81, objective="dating", contact_name="Sasha Example", target_id=b["id"])
    assert x["contact"] is None and x["blocker"]
    assert w.model_dump_json() == saved


@pytest.mark.parametrize("kwargs", [
    {"objective":"invented"}, {"constraint":"protect_stress"},
    {"objective":"career","constraint":"guaranteed"}, {"objective":"career","contact_name":"Someone"},
    {"objective":"home_savings","focus":"finances"}, {"objective":"career","plan_id":"career_push"},
])
def test_invalid_intents_fail_closed(kwargs):
    w = adult_world()
    before = w.model_dump_json()
    with pytest.raises(ValueError):
        conversational.voice_plan(w,81,**kwargs)
    assert w.model_dump_json() == before


def test_blocked_and_missing_primary_never_invent_choices():
    w = create_initial_world(42)
    x = conversational.voice_plan(w, 1, objective="home_savings", constraint="protect_stress")
    assert x["blocker"] and x["choices"] and not any(c["serves_objective"] for c in x["comparison"])
    assert conversational.voice_plan(w, 1, objective="home_savings", blocked=True)["choices"] == []
    assert conversational.voice_plan(w, 1000, objective="wellbeing")["choices"] == []


def test_named_family_is_not_substituted_for_unrelated_friend():
    w = adult_world()
    friend = next(c for c in living_relationships.contacts(w) if c["id"].startswith("friend_"))
    x = conversational.voice_plan(w, 81, objective="family", target_id=friend["id"])
    assert x["blocker"] and x["choices"] == []
    y = conversational.voice_plan(w, 81, focus="relationships", target_id=friend["id"])
    assert all(c["target_id"] == friend["id"] for c in y["choices"])
    assert y["moment"] is None
