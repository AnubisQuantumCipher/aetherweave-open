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


def test_questions_offer_distinct_read_only_invitations(family):
    from aetherweave.simulation import living_moments

    world, target, baby = family
    before = world.model_dump_json()
    questions = [("Mom, can we talk about the bullying at school?", "walk", "safer", 0),
                 (f"How is {baby} doing?", "park", "born", 1)]
    for question, activity, word, index in questions:
        view = conversational.contact_brief(world, 9, target, question)
        assert word in view["reply"] and view["reply_is_simulated"]
        assert activity in view["spoken_summary"] and "No invitation" in view["spoken_summary"]
        invitation = view["topic_preview"]
        assert invitation["event_index"] == view["topic_context"]["event_index"] == index
        assert invitation["args"] == dict(target_id=target, activities=[activity], mode="social", budget_cents=0)
        prediction = living_moments.preview(world, **invitation["args"])
        assert prediction["quoted_cents"] == 0 and prediction["response"] == "accept"
        assert "topic_preview" not in conversational.contact_brief(world, 9, target, question, blocked=True)
    assert world.model_dump_json() == before
    world.graph.get(target, world.protagonist_id).trust = 5
    guarded = conversational.contact_brief(world, 9, target, baby)
    assert "topic_preview" not in guarded and guarded["next_step"] is None
    assert living_moments.preview(world, **invitation["args"])["response"] == "decline"


def test_unsupported_premises_do_not_authorize_followups(family):
    world, target, _ = family
    before = world.model_dump_json()
    for question in ("Did you bully me?", "You saw the bullying?", "How is baby Nori doing?",
                     "Did you have a baby?", "baby Mikael recovered", "Did you promise me?"):
        view = conversational.contact_brief(world, 9, target, question)
        assert view["topic_context"] is None and "confirm" in view["reply"]
        assert view["next_step"] is None and "topic_preview" not in view and "npc_offer" not in view
    assert world.model_dump_json() == before


def test_player_promise_is_not_an_npc_offer(family):
    world, target, _ = family
    living_relationships.interact(world, target, "make_promise")
    world.current_year += 1
    from aetherweave.simulation import living_moments as moments
    args = (target, ["walk"], "social", 0)
    quote = moments.preview(world, *args)
    assert quote["response"] == "accept"
    moments.decide(world, *args, quote["offer_digest"])
    view = conversational.contact_brief(world, 10, target, "my promise")
    assert "You promised" in view["reply"] and "npc_offer" not in view
    assert living_relationships.scene(world, target, "Did you promise me?")["topic_context"] is None
    index = view["topic_context"]["event_index"]
    assert view["next_step"]["action"] == "keep_promise" and view["next_step"]["evidence"] == index
    before = world.model_dump_json()
    with pytest.raises(ValueError):
        living_relationships.interact(world, target, "keep_promise", index - 1)
    assert before == world.model_dump_json()
    living_relationships.interact(world, target, "keep_promise", index)
    after = living_relationships.scene(world, target, "my promise")
    assert after["topic_context"]["kind"] == "kept" and "made time" in after["reply"]
    assert after["pending_promises"] == []


def test_multiple_births_require_name_or_year(family):
    world, target, baby = family
    first = world.current_year
    mother = world.characters[target]
    world.current_year += 1
    child = NpcBackgroundAgent()._maybe_npc_child(world, mother, world.current_year, Random(31))
    assert child and child.name.split()[0] != baby.split()[1]
    world.event_log.append(_npc_child_event(world, world.current_year, mother, child))
    ambiguous = living_relationships.scene(world, target, "baby")
    assert ambiguous["topic_context"] is None and "topic_preview" not in ambiguous
    named = living_relationships.scene(world, target, baby)
    dated = living_relationships.scene(world, target, "baby", memory_year=first)
    assert named["topic_context"] == dated["topic_context"]
    assert named["topic_context"]["year"] == first


PAIR = "Can we talk about your coaching and the bullying at school?"


def test_school_sources_remain_independent_and_year_scoped(family):
    world, mother, _ = family
    world.current_year += 1
    coach, = MentorAgent().tick(world, world.current_year, lambda _: Random(31))
    world.event_log.append(coach)
    father = coach.actor_id
    before = world.model_dump_json()
    view = conversational.contact_brief(world, 9, father, PAIR)
    school, session = view["topic_evidence"]
    assert school["scope"] == "journal_only" and school["year"] == 2003
    assert session["year"] == 2004 and session["description"] == coach.description
    assert all(record["cause_id"] is None for record in (school, session))
    assert view["topic_preview"]["args"]["activities"] == ["walk"]
    assert "npc_offer" not in view and view["next_step"] is None
    for year, expected in ((2003, school), (2004, session)):
        single = conversational.contact_brief(world, 9, father, PAIR, year)
        assert single["topic_evidence"] == [expected]
        assert "no matching" in single["reply"] and "topic_preview" not in single
        assert single["next_step"] is None
    other = conversational.contact_brief(world, 9, mother, PAIR)
    assert other["topic_evidence"] == [school] and coach.description not in other["spoken_summary"]
    for target, text, year in ((mother, "Dad, " + PAIR, None), (father, PAIR, 2002),
                               (father, "Zara, " + PAIR, None), ("friend_0_of_prot_42", PAIR, None),
                               (father, "Did your coaching cause the bullying?", None)):
        unknown = conversational.contact_brief(world, 9, target, text, year)
        assert unknown["topic_context"] is None and "topic_evidence" not in unknown
        assert "topic_preview" not in unknown and unknown["next_step"] is None
    blocked = conversational.contact_brief(world, 9, father, PAIR, blocked=True)
    assert not blocked["choices"] and "topic_preview" not in blocked
    assert before == world.model_dump_json()


def test_school_evidence_death_low_trust_and_spoofing(family):
    world, _, _ = family
    event, = MentorAgent().tick(world, world.current_year, lambda _: Random(31))
    target = event.actor_id
    world.event_log.append(event)
    world.graph.get(target, world.protagonist_id).trust = 5
    wary = living_relationships.scene(world, target, PAIR)
    assert "topic_preview" not in wary and wary["reply"] == living_relationships.scene(world, target)["reply"]
    world.characters[target].death_year = world.current_year
    dead = living_relationships.scene(world, target, PAIR)
    assert not dead["alive"] and not dead["choices"] and "topic_preview" not in dead
    assert len(dead["topic_evidence"]) == 2 and "no longer available" in dead["reply"]
    world.event_log.append(event.model_copy(deep=True))
    assert living_relationships.scene(world, target, PAIR)["topic_context"] is None
    world.event_log.pop()
    event.cause_id = 0
    single = living_relationships.scene(world, target, PAIR)
    assert [r["event_index"] for r in single["topic_evidence"]] == [0]
    world.event_log[0].description = "An unrelated child."
    assert living_relationships.scene(world, target, PAIR)["topic_context"] is None
