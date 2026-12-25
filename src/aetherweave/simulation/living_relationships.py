"""Evidence-grounded fictional conversations and consequential commitments.

The existing WorldState event log and directed graph remain authoritative.
No LLM output, text prompt, or inferred memory can change game state.
"""
from __future__ import annotations

import math
import re
from typing import Any

from aetherweave.models import Event, Memory, WorldState
from aetherweave.models.family import FamilyTree

ORIGIN = "rule:living_relationships"
MAX_EVENTS = 20_000
MAX_CONTACTS = 12
MAX_MEMORIES = 6
MAX_PENDING = 8
ACTIONS = ("appreciate", "apologize", "make_promise", "keep_promise", "close_promise", "break_promise", "gift_support")
RESOLVED = {"kept", "broken", "missed", "cancelled"}
LABELS = {
    "appreciate": "Tell them you appreciate them",
    "apologize": "Apologize for a recorded hurt",
    "make_promise": "Promise to make time next year (requires a completed social outing and separate acknowledgment, no agreement yet)",
    "keep_promise": "Acknowledge time already spent together",
    "close_promise": "Close without meeting (no penalty or relationship points)",
    "break_promise": "Tell them you cannot keep your promise",
    "gift_support": "Give $50 from your fictional savings (no relationship points or agreement)",
}


def _ledger(world: WorldState) -> list[Event]:
    if len(world.event_log) > MAX_EVENTS:
        raise ValueError("Relationship evidence limit reached; no relationship change applied.")
    return world.event_log


def _live(world: WorldState, pid: str) -> bool:
    person = world.characters.get(pid)
    return person is not None and person.birth_year <= world.current_year and person.death_year is None


def _known(world: WorldState, target: str) -> bool:
    actor = world.protagonist_id
    return target != actor and target in world.characters and bool(
        world.graph.get(actor, target) or world.graph.get(target, actor)
    )


def _kind(event: Event) -> str | None:
    if event.origin != ORIGIN or not event.tags or event.tags[0] != "living_relationship":
        return None
    return event.tags[1] if len(event.tags) > 1 else None


def _pending(world: WorldState, *, settlement: bool = False) -> dict[int, Event]:
    pending: dict[int, Event] = {}
    # New relationship records cannot be created beyond MAX_EVENTS; old worlds
    # without active commitments can still progress beyond the social query cap.
    events = world.event_log[:MAX_EVENTS] if settlement else _ledger(world)
    for i, e in enumerate(events):
        kind = _kind(e)
        if kind == "promise":
            pending[i] = e
        elif kind in RESOLVED and e.cause_id is not None:
            pending.pop(e.cause_id, None)
    return pending


def contacts(world: WorldState) -> list[dict[str, Any]]:
    actor = world.protagonist_id
    ids = {b if a == actor else a for a, b in world.graph.edges if actor in (a, b)}
    ranked = []
    for target in sorted(ids):
        if not _known(world, target):
            continue
        rel = world.graph.get(target, actor) or world.graph.get(actor, target)
        assert rel is not None
        ranked.append((-rel.salience, target))
    return [
        {"id": i, "name": world.characters[i].name, "alive": _live(world, i),
         "age": (world.characters[i].death_year if world.characters[i].death_year is not None
                 else world.current_year) - world.characters[i].birth_year}
        for _, i in sorted(ranked)[:MAX_CONTACTS]
    ]


_ALIASES = {"bullied": "bullying", "bully": "bullying", "baby": "child",
            "coached": "coaching", "coach": "coaching"}
_FILLER = frozenset([
    "the", "a", "an", "me", "about", "at", "my", "our", "your", "you", "do", "did",
    "how", "what", "was", "is", "are", "tell", "remember", "ask", "mom", "dad",
])


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[\w'-]+", text.casefold())
    return {_ALIASES.get(word, word) for word in words if word not in _FILLER}


def memory_scope(event: Event, actor: str, target: str, parents: set[str]) -> str | None:
    """Recorded actor and participants establish involvement, not private knowledge."""
    parties = set(event.involved)
    if event.actor_id is not None:
        parties.add(event.actor_id)
    if target not in parties:
        return None
    if actor in parties:
        return "shared_event"
    if parents.intersection(parties):
        return "parent_generation_event"
    return None


def _journal_scope(world: WorldState, event: Event, children: set[str]) -> str | None:
    # Older NPC births identify only the child. Require a directed family
    # link and matching birth year, never just a name in prose.
    if (event.origin == "agent:npc_background" and event.tags == ["npc", "child", "third_party"]
            and len(event.involved) == 1 and event.actor_id is None):
        child = event.involved[0]
        if child in children and world.characters[child].birth_year == event.year:
            return "family_record"
    # A curator event cannot establish participation, even before succession.
    if event.origin == "rule:curator" and not event.involved and event.actor_id is None:
        return "journal_only"
    return None


def _topic_request(topic: str) -> tuple[str, str]:
    """Recognize bounded questions. Never discard an alleged actor or outcome."""
    words = " ".join(re.findall(r"[\w'-]+", topic.casefold()))
    address = words.partition(" ")[0]
    words = re.sub(r"^(?:mom|dad) ", "", words)
    words = re.sub(r"^(?:can we talk about|tell me about|what about|do you remember|ask about) (?:the )?", "", words)
    if "coaching" in words.split():
        parts = words.split(" and ")
        coaching = {"coaching", "your coaching", "our coaching session", "coaching session", "my coaching"}
        school = {"bullying", "the bullying", "bullying at school", "the bullying at school",
                  "being bullied at school", "school bullying", "my school history"}
        if len(parts) == 2 and coaching.intersection(parts) and school.intersection(parts):
            return "school_coaching", address if address in {"mom", "dad"} else ""
    if words in {"bullying", "the bullying", "bullying at school", "the bullying at school",
                 "bullied", "bullied at school", "being bullied", "i was bullied", "school bullying"}:
        return "bullying", ""
    if "bullying" in _tokens(topic):
        return "unsupported", ""
    if words.startswith("how is baby ") and words.endswith(" doing"):
        words = words[7:-6]
    elif words.startswith("how is baby "):
        words = words[7:]
    if words == "baby" or words.startswith("baby "):
        return "birth", words[4:].strip()
    if "baby" in words.split():
        return "unsupported", ""
    if words in {"promise", "my promise", "our promise", "the promise", "my commitment"}:
        return "promise", ""
    if {"promise", "promised", "commitment"}.intersection(words.split()):
        return "unsupported", ""
    return "general", ""


def _topic_match(world, event, scope, request, wanted):
    kind, name = request
    if kind == "unsupported":
        return False
    if kind == "bullying":
        return (scope == "journal_only" and event.title == "Bullied at school"
                and event.tags == ["social", "childhood", "trauma"])
    if kind == "birth":
        if scope != "family_record":
            return False
        child = world.characters[event.involved[0]]
        full = " ".join(child.name.casefold().split())
        return bool(full) and name in {"", full, full.split()[0]}
    if kind == "promise":
        return (scope == "shared_event" and event.actor_id == world.protagonist_id
                and _kind(event) in {"promise", *RESOLVED})
    return bool(wanted) and wanted <= _tokens(event.title[:160] + " " + event.description[:500])


def _life_start(world: WorldState) -> int:
    """The two legacy writers omit the pupil ID. Never carry their subjects across a handoff."""
    events = _ledger(world)
    for i in range(len(events) - 1, -1, -1):
        event = events[i]
        if event.origin == "rule:legacy_playtest":
            if event.tags == ["family", "inheritance"] and event.involved[:1] == [world.protagonist_id]:
                return i + 1
            return len(events)
    return 0 if world.protagonist_id == f"prot_{world.seed}" else len(events)


def _pupil_record(world, target, event, index, start):
    """Match the existing curator and mentor formats without granting witness status."""
    child, coach = world.protagonist(), world.characters[target]
    if index < start or event.cause_id is not None or event.category != "social":
        return False
    age = event.year - child.birth_year
    if event.origin == "rule:curator":
        return (6 <= age <= 14 and event.tags == ["social", "childhood", "trauma"]
                and event.actor_id is None and not event.involved
                and event.description == f"A rough patch at school left {child.name} dreading mornings.")
    return (age >= 0 and event.actor_id == target and event.involved == [target]
            and event.tags == ["mentor"] and event.title == f"Coaching session with {coach.name}"
            and event.year - coach.birth_year >= 18
            and (coach.death_year is None or event.year <= coach.death_year)
            and event.description == (f"{coach.name} sits down with {child.name} for a focused "
                                      "coaching session — sharpening the craft, one nudge at a time."))


def _school_context(records):
    school = records.get("rule:curator")
    coach = records.get("agent:mentor")
    if not school and not coach:
        return None
    if school and coach:
        reply = (f"We had a coaching session in {coach['year']}. Your journal mentions bullying "
                 f"in {school['year']}. What would help most today, talking about school or revisiting coaching?")
    elif school:
        reply = "I can find the school entry, but no matching coaching session with me. How did school feel then?"
    else:
        reply = "I can find our coaching session, but no matching school entry. What do you remember about that session?"
    return {"sources": [r for r in (school, coach) if r], "prompt": reply}


def _paired_school(world, target, request, parents, year, start):
    actor = world.protagonist_id
    role = {"mom": "mother", "dad": "father"}.get(request[1])
    if target not in parents or (role and target != f"{role}_of_{actor}"):
        return [], None
    records = {}
    edge = world.graph.get(actor, target)
    markers = [h["year"] for h in edge.history[:128] if h.get("kind") == "mentor_tagged"
               and type(h.get("year")) is int] if edge else []
    for i, event in enumerate(_ledger(world)):
        if event.year > world.current_year or (year is not None and event.year != year):
            continue
        if event.origin == "agent:mentor":
            if len(markers) != 1 or not world.protagonist().birth_year <= markers[0] <= event.year:
                continue
        elif event.origin != "rule:curator" or event.title != "Bullied at school":
            continue
        if not _pupil_record(world, target, event, i, start):
            continue
        prior = records.get(event.origin)
        if prior and prior["year"] == event.year:
            return [], None
        if prior is None or prior["year"] < event.year:
            records[event.origin] = {
                "event_index": i, "year": event.year, "title": event.title[:160],
                "description": event.description[:500], "origin": event.origin, "cause_id": None,
                "scope": "journal_only" if event.origin == "rule:curator" else "parent_generation_event",
                "kind": None,
            }
    coach = records.get("agent:mentor")
    return ([coach] if coach else []), _school_context(records)


def _memories(world: WorldState, target: str, topic: str,
              year: int | None) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    actor = world.protagonist_id
    wanted = _tokens(topic)
    request = _topic_request(topic)
    matched_child = None
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    parents = tree.parents.get(actor, set())
    children = tree.children.get(target, set())
    start = _life_start(world)
    if request[0] == "school_coaching":
        return _paired_school(world, target, request, parents, year, start)
    ranked = []
    context = None
    for i, event in enumerate(_ledger(world)):
        if event.year > world.current_year or (year is not None and event.year != year):
            continue
        pupil = event.origin == "agent:mentor" or (
            event.origin == "rule:curator" and event.title == "Bullied at school")
        if pupil and not _pupil_record(world, target, event, i, start):
            continue
        scope = memory_scope(event, actor, target, parents)
        if scope is None and wanted:
            scope = _journal_scope(world, event, children)
        if scope is None:
            continue
        title, description = event.title[:160], event.description[:500]
        matches = _topic_match(world, event, scope, request, wanted)
        record = {"event_index": i, "year": event.year, "title": title, "description": description,
                  "scope": scope, "kind": _kind(event), "cause_id": event.cause_id,
                  "origin": event.origin[:120]}
        if scope in {"journal_only", "family_record"}:
            if matches:
                if request[0] == "birth":
                    child_id = event.involved[0]
                    if matched_child is not None and matched_child != child_id:
                        return [], None
                    matched_child = child_id
                    record["child_name"] = world.characters[child_id].name[:120]
                context = record
            continue
        importance = 12 if _kind(event) in {"promise", *RESOLVED, "apologize"} else (
            8 if set(event.tags) & {"death", "loss", "inheritance", "marriage", "birth", "betrayal"} else 2
        )
        recency = max(0, 12 - (world.current_year - event.year))
        # Prioritize matches before truncation. A unique log index prevents
        # tuple comparisons from ever reaching the event dictionary.
        score = 0 if year is not None or request[0] == "promise" else importance + recency
        ranked.append((matches, score, i, record))
        ranked.sort(reverse=True)
        if len(ranked) > MAX_MEMORIES:
            ranked.pop()
    if ranked and ranked[0][0]:
        context = ranked[0][3]
    return [item[3] for item in ranked], context


def _topic_note(context: dict[str, Any] | None) -> str:
    if context is None:
        return "No matching scoped record found. Ask for a different topic or year."
    if "sources" in context:
        return " ".join(_source_note(record) for record in context["sources"]) + (
            " These records establish neither a causal link nor who witnessed the school incident."
            if len(context["sources"]) == 2 else " Only one topic has matching evidence.")
    return _source_note(context)


def _source_note(context):
    scope = {"shared_event": "Shared event", "parent_generation_event": "Parent generation",
             "journal_only": "Journal only, participants unknown",
             "family_record": "Family record, contact linked as parent"}[context["scope"]]
    return (f"{scope} (event #{context['event_index']}, {context['year']}). "
            f"{context['title']}. {context['description']}")


def _open_for(world: WorldState, target: str, pending: dict[int, Event]) -> list[tuple[int, Event]]:
    return [(i, e) for i, e in pending.items() if e.involved == [world.protagonist_id, target]]


def _hurt(world: WorldState, target: str) -> int | None:
    actor = world.protagonist_id
    from collections import Counter

    ledger = _ledger(world)
    apologized = {e.cause_id for e in ledger if _kind(e) == "apologize"}
    resolutions = Counter(e.cause_id for e in ledger if _kind(e) in RESOLVED)
    for i in range(len(world.event_log) - 1, -1, -1):
        e = world.event_log[i]
        if i in apologized or _kind(e) not in {"broken", "missed"}:
            continue
        source = e.cause_id
        if type(source) is not int or not 0 <= source < i or resolutions[source] != 1:
            continue
        promise = ledger[source]
        if (e.actor_id == promise.actor_id == actor and e.involved == promise.involved == [actor, target]
                and promise.tags == ["living_relationship", "promise"] and promise.origin == ORIGIN
                and promise.cause_id is None and promise.impacts.get("due_year") == promise.year + 1
                and e.tags == ["living_relationship", _kind(e)]
                and promise.year < e.year <= world.current_year
                and (e.year == promise.year + 1 or _kind(e) == "missed")):
            return i
    return None


def _spent(world: WorldState, target: str) -> bool:
    return any(
        e.year == world.current_year and e.involved == [world.protagonist_id, target]
        and _kind(e) in {*ACTIONS, *RESOLVED, "promise"}
        for e in _ledger(world)
    )


def _reply(world: WorldState, active: bool, trust: float, affection: float, extraversion: float, topic: str,
           context: dict[str, Any] | None) -> str:
    if not active:
        reply = "This person is no longer available for a conversation. The shared history remains."
    elif trust < 30:
        reply = "I need to see what you do, not just hear what you say."
    elif affection < -15:
        reply = "Things between us have been difficult. I am not ready to pretend otherwise."
    elif extraversion > 0.7:
        reply = "I'm glad we can talk. What's on your mind?"
    else:
        reply = "I'm listening. Tell me what matters to you."
    if active and topic.strip() and trust >= 30 and affection >= -15:
        if context is None:
            reply = "I can’t confirm that from the records we have. Can you give me a name, year or shorter topic?"
        elif "sources" in context:
            reply = context["prompt"]
        elif context["origin"] == "agent:mentor" and context["scope"] != "journal_only":
            reply = "What part of that coaching session would you like to revisit?"
        elif context["scope"] == "journal_only" and "bullying" in _tokens(context["title"]):
            reply = (f"The journal mentions bullying at school in {context['year']}. "
                     "It doesn’t say who was there. What would help you feel safer on school mornings?")
        elif context["scope"] == "journal_only":
            reply = "What would you like me to understand about what happened that year?"
        elif context["scope"] == "family_record":
            child = context.get("child_name", "The child")
            reply = (f"{child} was born in {context['year']}. That entry doesn’t say how things are going now. "
                     "What part of welcoming a new family member would you like to talk about?")
        elif context["scope"] == "shared_event" and context["kind"] == "promise":
            reply = "You promised to make time. That leaves the choice to both of us."
        elif context["scope"] == "shared_event" and context["kind"] == "kept":
            from .living_moments import TIME_TAG
            linked = TIME_TAG in world.event_log[context["event_index"]].tags
            reply = ("You made time for me. What did that commitment mean to you?" if linked else
                     "The record marks your promise as kept. What did that commitment mean to you?")
        elif context["scope"] == "shared_event" and context["kind"] in {"broken", "missed"}:
            reply = "That time together fell through. What would you like me to understand?"
        elif context["scope"] == "parent_generation_event":
            reply = f"What made you curious about your family in {context['year']}?"
        else:
            reply = f"What stands out to you about that time together in {context['year']}?"
    return reply


def scene(world: WorldState, target: str, topic: str = "", *, memory_year: int | None = None) -> dict[str, Any]:
    if memory_year is not None and (type(memory_year) is not int or not 1800 <= memory_year <= min(world.current_year, 5000)):
        raise ValueError("Choose a recorded year, not a future year.")
    if not _known(world, target) or type(topic) is not str or len(topic) > 200:
        raise ValueError("Choose an existing contact and a short topic.")
    if not _live(world, world.protagonist_id):
        raise ValueError("This life has ended.")
    actor = world.protagonist_id
    npc = world.characters[target]
    rel = world.graph.get(target, actor)
    active = _live(world, target)
    pending = _pending(world)
    promises = _open_for(world, target, pending)
    memories, context = _memories(world, target, topic, memory_year)
    trust = rel.trust if rel else 40.0
    affection = rel.affection if rel else 0.0
    reply = _reply(world, active, trust, affection, npc.traits.extraversion, topic, context)
    sources = context.get("sources") if context else None
    primary = sources[0] if sources else context
    direct_commitments = [(i, e) for i, e in enumerate(_ledger(world))
                          if e.involved == [actor, target] and _kind(e) in {"kept", "broken", "missed"}]
    kept = sum(_kind(e) == "kept" for _, e in direct_commitments)
    failed = len(direct_commitments) - kept
    summary = (f"{kept} commitment(s) kept and {failed} broken or missed between you two."
               if direct_commitments else "No resolved commitment between you two is recorded yet.")
    options: list[dict[str, Any]] = []
    followup = {}
    spent = active and _spent(world, target)
    if spent and not promises:
        followup["promise_note"] = (
            f"The relationship action for this person was used in {world.current_year}. "
            "An outing does not reopen it. Check next year's choices before making a new promise.")
    if active and not spent:
        if promises:
            i, e = promises[0]
            due = int(e.impacts["due_year"])
            if world.current_year == due:
                from .living_moments import completed_time
                done = completed_time(world, target, i)
                if done is None:
                    followup["promise_note"] = (
                        f"Your promise #{i} is due. Complete an accepted social outing together this year, "
                        "then acknowledge it separately. Annual bonding cannot keep it. You can close without losing trust. "
                        "Leaving it unresolved can count as missed.")
                    options.append({"id": "close_promise", "label": LABELS["close_promise"], "evidence": i})
                else:
                    followup["promise_note"] = (
                        f"Social outing #{done} is complete. Acknowledge it for promise #{i} before advancing. "
                        "No additional time or money will be spent.")
                    options.append({"id": "keep_promise", "label": f"{LABELS['keep_promise']} (outing #{done})",
                                    "evidence": i, "completion_index": done})
                options.append({"id": "break_promise", "label": LABELS["break_promise"], "evidence": i})
            elif world.current_year < due:
                options.append({"id": "break_promise", "label": LABELS["break_promise"], "evidence": i})
        else:
            options.append({"id": "appreciate", "label": LABELS["appreciate"], "evidence": None})
            hurt = _hurt(world, target)
            if hurt is not None:
                year = world.event_log[hurt].year
                options.append({"id": "apologize", "label": f"Apologize for the unkept promise in {year} (#{hurt})",
                                "evidence": hurt})
            player = world.protagonist()
            balance = player.finances.liquid_savings
            recipient = npc.finances.liquid_savings
            if (world.current_year-player.birth_year >= 18 and 100.0 <= balance <= 1e12
                    and math.isfinite(recipient) and abs(recipient) <= 1e12
                    and balance-(balance-50.0)==50.0 and (recipient+50.0)-recipient==50.0):
                options.append({"id": "gift_support", "label": LABELS["gift_support"], "evidence": None})
            if (len(pending) < MAX_PENDING and trust >= 15 and rel is not None
                    and world.graph.get(actor, target) is not None
                    and max(npc.birth_year, player.birth_year) + 5 <= world.current_year + 1):
                options.append({"id": "make_promise", "label": LABELS["make_promise"], "evidence": None})
    from aetherweave.simulation import relationship_journey as journey
    from aetherweave.simulation import shared_ambitions as ambition

    from .personal_contracts import union_record
    union=union_record(world,world.relationship_journey)
    from .living_moments import outing_options
    from .shared_journeys import eligibility
    invitation_blocker = journey.invitation_blocker(world, target)
    goal_blocker = ambition.participant_blocker(world, target)
    outings = outing_options(world, target)
    boundary = outings.pop("boundary", None)
    if boundary:
        followup["outing_boundary"] = boundary
        # Do not offer a new promise of shared time after a refusal.
        options = [item for item in options if item["id"] != "make_promise"]
        if any(item["id"] == "close_promise" for item in options):
            followup["promise_note"] = "You can close the promise now. It will also close without penalty at year end."
    if outings.get("blocker"):
        options = [item for item in options if item["id"] != "make_promise"]
        if any(item["id"] == "close_promise" for item in options):
            followup["promise_note"] = ("No outing is available with this contact. You can close the "
                                        "promise without losing trust before advancing the year.")
    if context and active and rel and trust >= 30 and affection >= -10 and rel.conflict < 55:
        activity = {"bullying": "walk", "birth": "park"}.get(_topic_request(topic)[0])
        if len(context.get("sources", [])) == 2:
            activity = "walk"
        if activity in outings["activities"] and "social" in outings["modes"]:
            followup["topic_preview"] = {
                "tool": "preview_living_moment", "event_index": primary["event_index"],
                "args": {"target_id": target, "activities": [activity], "mode": "social", "budget_cents": 0},
                "note": "Optional player invitation. Preview the independent response before confirmation. Nothing agreed.",
            }
    return {
        **followup,
        **({"union":union} if union and union["actor_id"]==world.protagonist_id and union["partner_id"]==target else {}),
        "contact_id": target, "name": npc.name, "year": world.current_year, "alive": active,
        "age": (npc.death_year if npc.death_year is not None else world.current_year) - npc.birth_year,
        **eligibility(world, target),
        "outing_options": outings,
        "invitation_blocker": invitation_blocker,
        "shared_goal_participant_blocker": goal_blocker,
        "reply": reply, "reply_is_simulated": True, "trust": round(trust, 2),
        "affection": round(affection, 2), "personality": npc.traits.model_dump(),
        "belief_about_player": dict(rel.read) if rel else {},
        "belief_confidence": rel.read_confidence if rel else 0.0,
        "memories": memories, "topic_context": primary,
        **({"topic_evidence": sources} if sources else {}),
        "topic_note": _topic_note(context) if topic.strip() else "",
        "reflection": {"kind": "derived", "evidence_ids": [i for i, _ in direct_commitments][-MAX_MEMORIES:],
                       "summary": summary, "kept": kept, "broken_or_missed": failed},
        "pending_promises": [{"event_index": i, "due_year": int(e.impacts["due_year"])}
                             for i, e in promises],
        "choices": options,
        "note": "This fictional reply is a simulation. Use the recorded facts; never invent a memory or promise. Reading does not advance time.",
    }


def _emit(world: WorldState, actor: str, target: str, kind: str, summary: str,
          affection: float, trust: float, cause: int | None = None,
          due: int | None = None, *, event_year: int | None = None) -> Event:
    when = world.current_year if event_year is None else event_year
    if len(_ledger(world)) >= MAX_EVENTS:
        raise ValueError("Relationship evidence capacity reached.")
    # The NPC's attitude is authoritative and changes asymmetrically.
    old = world.graph.get(target, actor)
    before_aff = old.affection if old else 0.0
    before_trust = old.trust if old else 40.0
    # A transfer cannot create a reciprocal edge, reset neglect or buy points.
    if kind == "gift_support":
        impacts = {"affection_delta": 0.0, "trust_delta": 0.0}
    else:
        rel = world.graph.update_from_event(target, actor, when, ORIGIN, affection, trust, summary)
        impacts = {"affection_delta": rel.affection - before_aff, "trust_delta": rel.trust - before_trust}
    if due is not None:
        impacts["due_year"] = float(due)
    event = Event(year=when, category="social", title=kind.replace("_", " ").title(),
                  description=summary, involved=[actor, target], actor_id=actor, tags=["living_relationship", kind],
                  impacts=impacts, origin=ORIGIN, cause_id=cause)
    index = len(world.event_log)
    world.event_log.append(event)
    npc = world.characters[target]
    npc.memories.append(Memory(year=when, text=summary, valence=max(-1., min(1., trust / 8)),
                               tags=["living_relationship", kind, f"event_index:{index}"],
                               salience=2.0 if kind in RESOLVED else 1.0, involved=[actor, target]))
    return event


def interact(world: WorldState, target: str, action: str, evidence: int | None = None) -> Event:
    view = scene(world, target)
    if type(action) is not str or action not in ACTIONS or (evidence is not None and type(evidence) is not int):
        raise ValueError("Invalid relationship decision.")
    if not any(c["id"] == action and c["evidence"] == evidence for c in view["choices"]):
        raise ValueError("Decision not available. Read the current relationship scene.")
    actor = world.protagonist_id
    npc = world.characters[target]
    name = npc.name
    # Trait-sensitive response; bounded actual delta is recorded after graph clamping.
    warmth = 1 + npc.traits.agreeableness * 0.15
    if action == "appreciate":
        return _emit(world, actor, target, action, f"You expressed appreciation to {name}.", 3.0 * warmth, 1.0)
    if action == "apologize":
        return _emit(world, actor, target, action, f"You apologized to {name} for the recorded broken commitment.", 2.0 * warmth, 2.0, evidence)
    if action == "gift_support":
        if len(_ledger(world)) >= MAX_EVENTS:
            raise ValueError("Relationship evidence capacity reached.")
        world.protagonist().finances.transfer_to(npc.finances, 5000, donor_id=actor, recipient_id=target)
        event = _emit(world, actor, target, action, f"You gave {name} $50 from your fictional savings.", 0.0, 0.0)
        event.impacts["gift_amount"] = 50.0
        return event
    if action == "make_promise":
        return _emit(world, actor, target, "promise", f"You promised to make time for {name} next year. No outing has been agreed through this promise.", 1.0, 0.0, due=world.current_year + 1)
    if action == "close_promise":
        return _close_without_meeting(world, actor, target, evidence, world.current_year)
    if action == "keep_promise":
        from .living_moments import TIME_INDEX, TIME_TAG
        done = next(c["completion_index"] for c in view["choices"] if c["id"] == action)
        event = _emit(world, actor, target, "kept",
                      f"You kept your promise to {name} through the recorded outing #{done}.",
                      5.0 * warmth, 8.0, evidence)
        event.title = "Promise kept through recorded outing"
        event.tags.append(TIME_TAG)
        event.impacts[TIME_INDEX] = float(done)
        return event
    return _emit(world, actor, target, "broken", f"You told {name} that you would not keep your promise.", -3.0, -6.0, evidence)


def _close_without_meeting(world, actor, target, source, year):
    if len(_ledger(world)) >= MAX_EVENTS:
        raise ValueError("Relationship evidence capacity reached.")
    event = Event(year=year, category="social", title="Promise closed",
                  description=f"Promise #{source} closed without counting shared time or changing trust.",
                  involved=[actor, target], actor_id=actor, tags=["living_relationship", "cancelled"],
                  origin=ORIGIN, cause_id=source, impacts={"trust_delta": 0.0, "affection_delta": 0.0})
    world.event_log.append(event)
    return event


def settle_promises(world: WorldState, *, completed_year: int | None = None) -> list[Event]:
    """Record expiry once, before v2's closing memory and journey phases.

    Legacy callers may still invoke after year increment. The explicit
    completed year is the frozen completed turn, not a clock mutation.
    """
    if completed_year is not None and (type(completed_year) is not int or completed_year != world.current_year):
        raise ValueError("Promise settlement must bind the completed turn")
    when = world.current_year - 1 if completed_year is None else completed_year
    results = []
    pending = _pending(world, settlement=True)
    if not pending:
        return results
    if len(world.event_log) >= MAX_EVENTS:
        raise ValueError("Relationship evidence capacity reached with an unresolved promise.")
    if len(pending) > MAX_PENDING:
        raise ValueError("Invalid commitment ledger.")
    for i, e in pending.items():
        actor, target = e.involved
        if not _live(world, actor) or not _live(world, target):
            # Neither loss nor an heir's different identity is a broken promise.
            name = world.characters[target].name if target in world.characters else "the contact"
            event = Event(year=when, category="social", title="Promise closed",
                          description=f"The promise involving {name} is no longer possible.",
                          involved=[actor, target], tags=["living_relationship", "cancelled"],
                          origin=ORIGIN, cause_id=i)
            if len(_ledger(world)) >= MAX_EVENTS:
                raise ValueError("Relationship evidence capacity reached.")
            world.event_log.append(event)
            results.append(event)
        elif when + 1 > int(e.impacts["due_year"]):
            from .living_moments import ORIGIN as MOMENT_ORIGIN, validate_committed_world
            if any(row.origin == MOMENT_ORIGIN and row.involved == [actor, target]
                   and row.year == when and row.tags[1:2] == ["response"] and row.tags[5:6] == ["decline"]
                   for row in _ledger(world)):
                validate_committed_world(world)
                results.append(_close_without_meeting(world, actor, target, i, when))
                continue
            name = world.characters[target].name
            results.append(_emit(world, actor, target, "missed",
                                 f"You missed your commitment to {name}.", -4.0, -8.0, i, event_year=when))
    return results


def family_snapshot(world: WorldState) -> dict[str, Any]:
    """Bounded, read-only family graph around the current life."""
    actor = world.protagonist_id
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    from .personal_contracts import household, spouse_id
    spouse=spouse_id(world,actor)
    known = {actor}
    if spouse:
        known.add(spouse)
    frontier = [actor]
    for _ in range(3):
        found: set[str] = set()
        for node in frontier:
            found.update(tree.parents.get(node, set()))
            found.update(tree.children.get(node, set()))
        next_layer = sorted((found & world.characters.keys()) - known)
        frontier = next_layer[:max(0, 48-len(known))]
        known.update(frontier)
        if not frontier:
            break
    nodes = [{"id": i, "name": world.characters[i].name,
              "birth_year": world.characters[i].birth_year,
              "death_year": world.characters[i].death_year,
              "is_player": i == actor, "is_contact": _known(world, i)}
             for i in sorted(known)]
    edges = [{"parent": p, "child": c} for c in sorted(known)
             for p in sorted(tree.parents.get(c, set()) & known)]
    return {**({"household":household(world,actor)} if spouse else {}),
            "protagonist_id": actor, "year": world.current_year, "nodes": nodes,
            "edges": edges[:128], "bounded": len(known) >= 48 or len(edges) > 128,
            "note": "Recorded kinship only. No invented relatives."}


def _recap_kind(event: Event) -> str | None:
    """Classify recorded milestones, not unverified prose or mere author intentions."""
    from .personal_contracts import accepted_contract
    milestone=accepted_contract(event)
    if milestone:
        return "marriage" if milestone=="wedding" else "shared_home"
    direct = _kind(event)
    if direct is not None:
        return direct
    tags = set(event.tags)
    if event.origin == "rule:shared_ambition" and len(event.tags)==3 and event.tags[0]=="shared_ambition" and event.tags[1] in {
            "proposed", "counter_proposed", "accept", "counter", "decline", "annual_measurement", "withdrawn", "achieved", "expired", "impossible", "declined"}:
        return "shared_ambition_"+event.tags[1]
    if event.origin == "rule:engine" and event.title.startswith("Death by "):
        if {"death", "terminal_year"} <= tags:
            return "death"  # v2 uses the actual applied vitality delta.
        if event.impacts.get("vitality") == -100:
            return "death"  # v1 lacked an explicit terminal tag.
    if event.origin == "rule:family_plan" and event.tags==["family_plan","birth"]:
        return "birth"
    if event.origin == "agent:family":
        for tag in ("death", "birth", "marriage", "inheritance"):
            if tag in tags:
                return tag
    if event.origin == "agent:npc_background" and "npc" in tags:
        if "marriage" in tags:
            return "marriage"
        if "child" in tags:
            return "birth"
    if event.origin == "agent:wedding" and "ceremony" in tags:
        return "wedding"
    if event.origin == "agent:career" and tags & {"promo", "promotion"}:
        return "promotion"
    if event.origin == "agent:education" and "graduation" in tags:
        return "graduation"
    if event.origin in {"agent:children_growth", "agent:aspirations", "agent:achievement_notifier", "agent:skill_ladder"}:
        if tags & {"achievement", "ribbon"}:
            return "achievement"
        if "milestone" in tags:
            return "milestone"
    if event.origin == "rule:family_callback" and "callback" in tags:
        return "family_callback"
    if "inheritance" in tags and event.origin.startswith("rule:"):
        return "inheritance"
    if event.origin == "rule:curator" and "storylet" in tags:
        return "storylet"
    return None


def _recap_identity(world: WorldState, event: Event, kind: str) -> tuple[list[str], str | None]:
    """Preserve recorded IDs; infer legacy subject only when uniquely corroborated.

    Old family events omit the protagonist ID, and old engine death records
    omit all IDs. Never attribute those records to the *current* protagonist
    simply because an heir now owns the same world.
    """
    participants = list(dict.fromkeys(i for i in event.involved if i in world.characters))
    actor = getattr(event, "actor_id", None)
    if actor in world.characters:
        if actor not in participants:
            participants.append(actor)
        return participants, actor
    if event.origin == "rule:engine" and kind == "death":
        if "terminal_year" in event.tags:
            # v2 explicitly records the deceased participant. Death is not
            # a deed; do not fabricate an actor from a subject identity.
            return participants, None
        # Other same-year deaths have individual family-agent records.
        # Exclude only identities evidenced by those records.
        others = {i for e in world.event_log if e.year == event.year
                  and e.origin == "agent:family" and "death" in e.tags
                  for i in e.involved if i in world.characters
                  and e.title == f"Death of {world.characters[i].name}"}
        matches = [i for i, c in world.characters.items()
                   if c.death_year == event.year and i not in others]
    elif event.origin == "agent:family" and kind == "death":
        matches = [i for i in participants if world.characters[i].death_year == event.year
                   and event.title == f"Death of {world.characters[i].name}"]
    elif event.origin == "agent:family" and kind in {"birth", "marriage"}:
        suffix = " and partner welcome " if kind == "birth" else " marries "
        matches = [i for i, c in world.characters.items()
                   if event.description.startswith(c.name + suffix) and c.birth_year <= event.year
                   and (c.death_year is None or c.death_year >= event.year)]
    elif event.origin == "agent:npc_background":
        suffix = " had a child" if kind == "birth" else " married"
        matches = [i for i, c in world.characters.items()
                   if event.title == c.name + suffix and c.birth_year <= event.year
                   and (c.death_year is None or c.death_year >= event.year)]
    elif event.origin in {"agent:career", "agent:education"}:
        matches = [i for i, c in world.characters.items()
                   if event.description.startswith(c.name + " ") and c.birth_year <= event.year
                   and (c.death_year is None or c.death_year >= event.year)]
    else:
        matches = []
    if len(matches) == 1:
        actor = matches[0]
        if actor not in participants:
            participants.append(actor)
        return participants, actor
    return participants, None


ASPIRATION_NOTE = ("Recorded aspiration label. The game counts tags across world history. "
                   "Check separate personal evidence before describing an accomplishment.")


def _recorded_link(world, actor, target, kind, year):
    edge = world.graph.get(actor, target)
    return edge and any(h.get("kind") == kind and h.get("year") == year for h in edge.history[:256])


def _family_source(world, event, actor, marriage):
    """Return a distinct counterpart or child ID, never infer identity from prose."""
    ids = event.involved
    if (event.actor_id != actor or event.category != "family" or not 2 <= len(ids) <= 3
            or len(set(ids)) != len(ids) or actor not in ids):
        return None
    for pid in ids:
        person = world.characters.get(pid)
        if (person is None or person.id != pid or person.birth_year > event.year
                or (person.death_year is not None and person.death_year < event.year)):
            return None
    if marriage:
        if (event.origin == "agent:family" and event.tags == ["family", "marriage"]
                and len(ids) == 2 and ids[-1] == actor
                and all(event.year - world.characters[i].birth_year >= 18 for i in ids)
                and _recorded_link(world, actor, ids[0], "marriage", event.year)
                and _recorded_link(world, ids[0], actor, "marriage", event.year)):
            return ids[0]
        return None
    if event.origin == "agent:family" and event.tags == ["family", "child", "birth"] and ids[-1] == actor:
        child = ids[0]
    elif (event.origin == "rule:family_plan" and event.tags == ["family_plan", "birth"]
          and len(ids) == 3 and ids[0] == actor):
        child = ids[2]
    else:
        return None
    if world.characters[child].birth_year != event.year or world.characters[actor].birth_year >= event.year:
        return None
    if _recorded_link(world, actor, child, "parent_child", event.year):
        return child
    return None


def aspiration_review(world, index):
    """Separate the saved award from evidence available by that point in history."""
    events = _ledger(world)
    if type(index) is not int or not 0 <= index < len(events):
        raise ValueError("Invalid aspiration event index.")
    event = events[index]
    if event.origin != "agent:aspirations":
        return {}
    actor = event.actor_id if event.actor_id in world.characters else None
    result = {"recipient_id": actor, "current_protagonist": actor == world.protagonist_id,
              "status": "label_only", "note": ASPIRATION_NOTE}
    fields = {"aspiration_review": result}
    if (actor is None or event.category != "social" or len(event.tags) != 4
            or event.tags[:3] != ["aspiration", "milestone", "family_legacy"]):
        return fields
    milestone = event.tags[3]
    needed = {"fam_married": 1, "fam_first_child": 1, "fam_growing": 3}.get(milestone)
    if needed is None:
        return fields
    marriage = milestone == "fam_married"
    background = []
    refs = {}
    for i in range(index):
        source = world.event_log[i]
        if source.year > event.year:
            continue
        if (marriage and source.origin == "agent:npc_background"
                and source.tags == ["npc", "marriage", "third_party"] and len(background) < 3):
            background.append(i)
        if len(refs) < needed:
            person = _family_source(world, source, actor, marriage)
            if person is not None:
                refs.setdefault(person, i)
    if marriage and not refs and len(world.closed_journeys) <= 15:
        from .personal_contracts import union_record
        for journey in [*world.closed_journeys, world.relationship_journey]:
            if journey and journey.protagonist_id == actor:
                union = union_record(world, journey)
                if union and union["marriage_event"] < index and union["marriage_year"] <= event.year:
                    refs[union["partner_id"]] = union["marriage_event"]
                    break
    supported = len(refs) == needed
    fact = "marriage" if marriage else "parenthood"
    who = "this character" if result["current_protagonist"] else "the recorded recipient, not the current character"
    note = (f"Separate {fact} evidence for {who}: " + ", ".join(f"#{i}" for i in refs.values())
            if supported else f"This label does not establish {fact} for {who}.")
    if background:
        note += " NPC marriages " + ", ".join(f"#{i}" for i in background) + " are world events."
    result.update(status="separate_records" if supported else "unsubstantiated",
                  evidence_indices=list(refs.values()), npc_examples=background,
                  note="Recorded aspiration label. " + note + " No causal link or current status is implied.")
    return fields


def world_updates(world: WorldState, after: int = -1) -> dict[str, Any]:
    """Bounded, paginated recap of committed world history (including ancestors).

    Attribution is explicit where recorded, conservative for older events.
    An unrelated or ambiguous event is world history, not a claim that the
    current protagonist caused, participated in, or witnessed it.
    """
    events = _ledger(world)
    if type(after) is not int or not -1 <= after < len(events):
        raise ValueError("Invalid event cursor; refresh the active life.")
    selected = []
    has_more = False
    for i in range(after+1, len(events)):
        e = events[i]
        kind = _recap_kind(e)
        if e.origin=="rule:relationship_journey" and e.tags[2:3] in (["withdraw"],["npc_end"],["close_impossible"]):
            from .personal_contracts import union_record
            prior=next((j for j in [*world.closed_journeys,world.relationship_journey] if j and j.journey_id==e.tags[1]),None)
            record=union_record(world,prior)
            if record and record["closure_event"]==i:
                kind="divorce" if record["status"]=="divorced" else "marriage_ended"
        if kind is None or e.year > world.current_year:
            continue
        participants, actor = _recap_identity(world, e, kind)
        # A birth concerns the recorded child, not necessarily its parent.
        # Distinguish the associated actor from the subject of structural events.
        subject = actor
        if kind == "birth":
            children = [i for i in e.involved if i in world.characters
                        and world.characters[i].birth_year == e.year]
            subject = children[0] if len(children) == 1 else None
        elif kind == "death":
            deceased = [i for i in participants if world.characters[i].death_year == e.year]
            subject = actor if actor in deceased else (deceased[0] if len(deceased) == 1 else None)
        if e.origin == ORIGIN and world.protagonist_id not in participants:
            # Keep previous generation's private commitments out of the
            # current life's relationship recap.
            continue
        if len(selected) == 20:
            has_more = True
            break
        selected.append({**aspiration_review(world, i), "event_index": i, "year": e.year, "title": e.title,
                         "description": e.description[:500], "kind": kind, "cause_id": e.cause_id,
                         "origin": e.origin, "participant_ids": participants,
                         "recorded_participant_ids": [i for i in e.involved if i in world.characters],
                         "actor_basis": ("recorded" if getattr(e, "actor_id", None) in world.characters
                                         else "legacy_evidence" if actor is not None else "unknown"),
                         "subject_id": subject, "actor_id": actor,
                         "scope": "player_involved" if world.protagonist_id in participants else "world_history"})
    next_cursor = selected[-1]["event_index"] if has_more else len(events)-1
    return {"seed": world.seed, "protagonist_id": world.protagonist_id, "year": world.current_year,
            "cursor": next_cursor, "events": selected, "has_more": has_more}
