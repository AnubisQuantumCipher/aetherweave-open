"""Reproduce the actual Sol 6.2 synthetic player defects without private data."""
from pathlib import Path
import importlib
import tomllib
from contextlib import contextmanager

import pytest
from aetherweave.models import Event, WorldState
from aetherweave.simulation import create_initial_world, conversational, year_plan
from aetherweave.simulation import living_relationships as relations, relationship_journey as journey

def test_guided_memory_exact_event_across_reads_and_reload():
    world = create_initial_world(417)
    choice = next(c for c in year_plan.describe(world)["choices"] if c["id"].startswith("bond:") and "Yusuf" in c["label"])
    year_plan.run(world, choice["id"])
    saved = world.model_dump_json()
    world = WorldState.model_validate_json(saved)
    lead = year_plan.describe(world)["guide"]["memory_lead"]
    event = world.event_log[lead["event_index"]]
    assert event.actor_id == world.protagonist_id and world.protagonist_id not in event.involved
    assert lead["target_id"] in event.involved
    for result in [relations.scene(world, lead["target_id"]),
                   conversational.contact_brief(world, 2, lead["target_id"],memory_year=lead["year"])]:
        match = next(m for m in result["memories"] if m["event_index"] == lead["event_index"])
        assert match["scope"] == "shared_event" and match["description"] == event.description
    assert world.model_dump_json() == saved

def test_three_turn_opening_commitment_has_actionable_evidence():
    world = create_initial_world(417)
    first = conversational.voice_plan(world,1)
    assert first["moment"]["kind"] == "opening" and len(first["spoken_summary"].split()) < 65
    too_young = first["moment"]["contact"]["target_id"]
    assert world.current_year - world.characters[too_young].birth_year < 4
    assert not any(a["id"] == "make_promise" for a in relations.scene(world,too_young)["choices"])
    target = "friend_0_of_prot_417"
    assert any(a["id"]=="make_promise" for a in relations.scene(world,target)["choices"])
    promise = relations.interact(world,target,"make_promise")
    p = conversational.voice_plan(world,2)
    assert p["moment"]["kind"]=="promise" and "due in 2001" in p["spoken_summary"]
    idx = p["moment"]["evidence"]["event_index"]
    assert world.event_log[idx]==promise
    year_plan.run(world,"bond:"+target)
    world = WorldState.model_validate_json(world.model_dump_json())
    from aetherweave.simulation import living_moments as moments
    args = (target, ["walk"], "social", 0)
    quote = moments.preview(world, *args)
    assert quote["response"] == "accept"
    moments.decide(world, *args, quote["offer_digest"])
    before = world.model_dump_json()
    now = conversational.voice_plan(world,3)
    assert "due this year" in now["spoken_summary"]
    view = conversational.contact_brief(world,3,target)
    assert view["next_step"]["action"]=="keep_promise" and view["next_step"]["evidence"]==idx
    assert world.model_dump_json()==before
    kept = relations.interact(world,target,"keep_promise",idx)
    assert kept.cause_id==idx and world.current_year==2001
    result=conversational.contact_brief(world,4,target)
    assert all(m["event_index"] != idx or m["title"]==promise.title for m in result["memories"])
    assert any(m["cause_id"]==idx for m in result["memories"])
    assert result["reflection"]["kept"]==1
    actual = next(x for x in result["trust_history"] if x["event_index"]==len(world.event_log)-1)
    assert actual["delta_kind"]=="observed_event" and actual["delta_trust"]==8.0
    assert "no complete per-year ledger" in result["trust_note"]

def test_invitation_list_never_advertises_blocked_contacts():
    world = create_initial_world(417)
    for _ in range(13):
        year_plan.run(world,"health_focus")
    assert world.current_year-world.protagonist().birth_year == 18
    saved=world.model_dump_json()
    status=journey.status(world)
    candidates=status["invitation_contacts"]
    assert candidates
    assert bool(status["choices"])==any(c["eligible"] for c in candidates)
    for c in candidates:
        if c["eligible"]:
            assert journey.preview(world,c["id"],"invite_date")["response"] in {"accept","decline","refuse"}
        else:
            assert c["reason"]
            with pytest.raises(ValueError):journey.preview(world,c["id"],"invite_date")
    assert world.model_dump_json()==saved

def test_local_exact_year_search_old_event_not_recent_cap(monkeypatch):
    root=Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root/"integrations/chatgpt"))
    server=importlib.import_module("server")
    from continuity import Session
    world=create_initial_world(417)
    target=next(x["target_id"] for x in year_plan.describe(world)["choices"] if x["target_id"])
    year_plan.run(world,"bond:"+target)
    for i in range(260):
        world.event_log.append(Event(year=2001,category="social",title=f"Later {i}",description="Later recorded event"))
    state=Session(world=world,revision=2)
    before=state.model_dump_json()
    @contextmanager
    def read(*,write=False):
        assert not write
        yield state
    monkeypatch.setattr(server,"_session",read)
    assert not server.read_life_history(person="Yusuf")["events"]
    found=server.read_life_history(year=2000,person="Yusuf")
    assert any(e["event_index"]==0 for e in found["events"])
    assert state.model_dump_json()==before

def test_wheel_mcp_extras_declare_supported_major():
    root=Path(__file__).resolve().parents[1]
    extras=tomllib.loads((root/"pyproject.toml").read_text())["project"]["optional-dependencies"]
    for key in ("mcp","sites"):
        assert "mcp>=1.27.2,<2" in extras[key]
