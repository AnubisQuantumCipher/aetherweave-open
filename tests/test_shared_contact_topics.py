"""Disposable Shared engine reads, with events from the actual simulation writers."""
import json
from pathlib import Path
from random import Random

import pytest

from aetherweave.agents.mentor_agent import MentorAgent
from aetherweave.agents.npc_background_agent import NpcBackgroundAgent, _npc_child_event
from aetherweave.models import Event
from aetherweave.simulation import conversational, living_relationships
from aetherweave.simulation.engine import create_initial_world
from aetherweave.simulation.events import EventCurator


@pytest.fixture
def family():
    world = create_initial_world(42)
    world.current_year += 3
    mother = world.characters["mother_of_prot_42"]
    child = NpcBackgroundAgent()._maybe_npc_child(world, mother, world.current_year, Random(31))
    assert child
    template = next(t for t in EventCurator().catalog() if t.id == "childhood_bullied")
    world.event_log.extend([
        EventCurator._render(world, 8, template),
        _npc_child_event(world, world.current_year, mother, child),
    ])
    return world, mother.id, "baby " + child.name.split()[0]


def test_native_topic_reads_separate_history_from_narration(family, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    for path in ("integrations/chatgpt", "integrations/sites/native/source"):
        monkeypatch.syspath_prepend(str(root / path))
    import engine_case

    world, target, baby = family
    session = engine_case.Session(world=world, revision=9)
    before = session.payloads()
    raw = json.dumps({"active": before[0], "paused": None})
    replies = []
    for topic, scope, index in [("bullying", "journal_only", -2), (baby, "family_record", -1)]:
        direct = engine_case.inspect(raw, target, topic)
        brief = engine_case.inspect(raw, operation="inspect_contact", args={
            "target_id": target, "topic": topic, "memory_year": world.current_year,
        })
        assert direct["reply"] == brief["reply"] and brief["reply_is_simulated"]
        assert brief["revision"] == direct["revision"] == 9 and brief["read_only"]
        assert direct["memories"] == brief["memories"] == []
        context = brief["topic_context"]
        assert context == direct["topic_context"] and context["scope"] == scope
        assert context["event_index"] == len(world.event_log) + index
        assert context["description"] == world.event_log[index].description
        assert context["description"] in brief["spoken_summary"]
        assert "Simulated reply" in brief["spoken_summary"]
        assert brief["next_step"]["action"] in {item["id"] for item in direct["choices"]}
        replies.append(brief["reply"])
    assert replies[0] != replies[1]
    assert session.payloads() == before


def test_unrecorded_scope_wrong_person_year_or_name_and_future_are_excluded(family):
    world, target, baby = family
    friend = "friend_0_of_prot_42"
    assert living_relationships.scene(world, friend, baby)["topic_context"] is None
    assert living_relationships.scene(world, target, "baby Unrecorded")["topic_context"] is None
    wrong_year = conversational.contact_brief(world, 9, target, baby, world.current_year - 1)
    assert wrong_year["topic_context"] is None and not wrong_year["memories"]
    world.event_log[-1].year += 1
    world.event_log[-2].involved = [friend]
    for topic in (baby, "bullying", "what about the"):
        result = conversational.contact_brief(world, 9, target, topic)
        assert result["topic_context"] is None and "No matching" in result["spoken_summary"]


def test_matching_coach_survives_truncation_without_inventing_consent_or_cause(family):
    world, _, _ = family
    event, = MentorAgent().tick(world, world.current_year, lambda _: Random(31))
    target = event.actor_id
    world.event_log.append(event)
    for _ in range(8):
        world.event_log.append(Event(year=world.current_year, category="social", title="Other",
                                     description="Another event", involved=[target, world.protagonist_id]))
    world.graph.get(target, world.protagonist_id).trust = 10
    before = world.model_dump_json()
    view = conversational.contact_brief(world, 9, target, "coached", blocked=True)
    assert len(view["memories"]) == living_relationships.MAX_MEMORIES
    assert view["memories"][0] == view["topic_context"]
    assert view["topic_context"]["description"] == event.description
    assert view["topic_context"]["scope"] == "parent_generation_event"
    assert view["topic_context"]["cause_id"] is None
    assert view["reply"] == living_relationships.scene(world, target)["reply"]
    assert view["next_step"] is None and not view["choices"]
    assert world.model_dump_json() == before
