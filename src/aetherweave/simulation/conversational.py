"""Bounded spoken views of the authoritative simulation; never commit a turn.

These projections make existing rules easier to discuss. Neither a suggested
plan nor a contact's old memory is evidence of a future response.
"""
from __future__ import annotations

from typing import Any
import math

from aetherweave.models import WorldState
from aetherweave.models.family import FamilyTree
from aetherweave.simulation import living_relationships, year_plan, player_intent

MAX_SPOKEN_CHOICES = 3
MAX_ID = 200
MAX_EXACT_MEMORIES = 6


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _validate(revision: int, blocked: bool) -> None:
    if type(revision) is not int or not 1 <= revision <= 1000 or type(blocked) is not bool:
        raise ValueError("Read the current saved life first.")


def _identifier(value: str, *, optional: bool = False, limit: int = MAX_ID) -> None:
    if type(value) is not str or len(value) > limit or (not optional and not value):
        raise ValueError("Choose an identifier from the current saved life.")


def _attitudes(world: WorldState, target_id: str) -> dict[str, Any]:
    actor = world.protagonist_id
    if target_id == actor or target_id not in world.characters:
        raise ValueError("Choose an existing contact.")
    outward = world.graph.get(actor, target_id)
    inward = world.graph.get(target_id, actor)
    if outward is None and inward is None:
        raise ValueError("Choose an existing contact.")

    def recorded(edge: Any) -> dict[str, Any] | None:
        if edge is None:
            return None
        return {"trust": round(edge.trust, 2), "affection": round(edge.affection, 2)}

    return {"contact_id": target_id, "name": _clip(world.characters[target_id].name, 160),
            "player_toward_contact": recorded(outward),
            "contact_toward_player": recorded(inward),
            "scope": "Recorded directional attitudes; null means no recorded edge. "
                     "An attitude is not a guarantee of future behavior."}


def voice_plan(world: WorldState, revision: int, plan_id: str = "",
               target_id: str = "", blocked: bool = False, focus: str = "",
               objective: str = "", constraint: str = "", contact_name: str = "") -> dict[str, Any]:
    """Offer at most three actual plans, or explain one exact offered ID.

    A contact supplied for context is never treated as a target of a plan
    unless the existing offer explicitly identifies that same contact.
    """
    _validate(revision, blocked)
    _identifier(plan_id, optional=True, limit=80)
    _identifier(target_id, optional=True)
    if objective or constraint or contact_name:
        if plan_id or focus:
            raise ValueError("Compare an objective or inspect a focus/plan separately.")
        return player_intent.compare(world, revision, objective, constraint, target_id, contact_name, blocked)
    focuses = {"": (), "career": ("career_push", "education_study", "education_work", "practice:programming"),
                "finances": ("financial_focus", "career_push", "education_work"),
                "health": ("restore_balance", "health_focus", "practice:fitness"),
                "relationships": ("bond:", "social_time", "family_time"),
                "education": ("education_study", "education_work", "learn:"),
                "skills": ("practice:", "learn:"), "family": ("family_time", "bond:")}
    if type(focus) is not str or focus not in focuses:
        raise ValueError("Choose an offered focus, or request all plans with year_plan.")
    p = year_plan.describe(world)
    choices = [] if blocked or revision >= 1000 else [
        {**item, "label": _clip(item["label"], 200), "reason": _clip(item["reason"], 500),
         "tradeoff": _clip(item["tradeoff"], 700)} for item in p["choices"]
    ]
    guide = p["guide"]
    by_id = {choice["id"]: choice for choice in choices}
    selected = None
    if plan_id:
        if plan_id not in by_id:
            raise ValueError("That plan is not currently available; read the current life.")
        selected = by_id[plan_id]
    recommended = [by_id[key] for key in guide["recommended_choice_ids"] if key in by_id]
    goal = world.shared_ambition
    if goal is not None and goal.status == "active" and goal.current_terms.protagonist_id == world.protagonist_id:
        # Select only from genuinely offered annual plans, never synthesize
        # a career or targeted relationship action the engine did not offer.
        priority=["financial_focus", "bond:"+goal.current_terms.participant_id, "restore_balance"]
        keys=list(dict.fromkeys([k for k in priority if k in by_id]+[x["id"] for x in recommended]))
        recommended=[by_id[k] for k in keys]
    if focus or target_id:
        keys = list(dict.fromkeys(
            ([f"bond:{target_id}"] if target_id and focus in ("", "relationships", "family") else []) +
            [c["id"] for prefix in focuses[focus] for c in choices
             if (c["id"] == prefix or (prefix.endswith(":") and c["id"].startswith(prefix)))
             and (not target_id or c["target_id"] == target_id)]))
        relevant = [by_id[key] for key in keys if key in by_id]
        # An empty focus is explicit rather than silently substituting unrelated options.
        recommended = relevant
    spoken = recommended[:MAX_SPOKEN_CHOICES]
    context = None
    if not target_id and selected and selected["target_id"]:
        target_id = selected["target_id"]
    if target_id:
        context = _attitudes(world, target_id)
        context["plan_targets_contact"] = bool(selected and selected["target_id"] == target_id)
        context["future_response"] = "Unknown until a year is committed and measured."
    if selected:
        summary = f"{selected['label']}. {selected['reason']} {selected['tradeoff']}"
    elif spoken:
        # Short check-in first; each full rationale/tradeoff remains in the
        # exact offered choice and can be explained on request.
        summary = (guide["moment"]["headline"] + " " if not focus and not target_id else "") + " ".join(
            f"{i}. {c['label']}." for i, c in enumerate(spoken, start=1))
        summary += f" {len(choices)} plans are available; ask for all plans or a tradeoff, or choose one explicitly."
    else:
        summary = ("No offered annual plan matches this focus or contact. Ask for all plans."
                   if choices and (focus or target_id) else
                   "There is no available annual plan. Review the current life card first.")
    if goal is not None and goal.status == "active" and goal.current_terms.protagonist_id == world.protagonist_id:
        summary = "An independent shared home-readiness agreement is active. Read its recorded terms and actual progress; no plan guarantees readiness. " + summary
    if p["ruleset_version"] == 1:
        summary = p["ruleset_notice"] + " " + summary
    result = {"revision": revision, "year": p["year"], "name": _clip(p["name"], 160),
            "ruleset_version": p["ruleset_version"], "next_year_ruleset": p["next_year_ruleset"],
            "ruleset_notice": p["ruleset_notice"],
            "read_only": True, "spoken_summary": summary, "status": p["status"],
            "choices": spoken, "total_choices": len(choices), "selected": selected,
            "focus": focus or None, "all_plans_tool": "year_plan",
            "focus_note": "Only currently eligible plans matching this focus or named contact; not a predicted outcome." if focus or target_id else None,
            "contact_context": context, "moment": guide["moment"] if not focus and not target_id else None,
            "commit_instruction": "Do not commit from discussion alone. Only after the player "
                                  "explicitly chooses one plan, call play_planned_year with its "
                                  "exact ID and this revision. That advances exactly one fictional year.",
            "uncertainty": p["warning"]}
    if not selected and not focus and not target_id and goal is not None and goal.status in {"active", "countered"}:
        from aetherweave.simulation.shared_ambitions import life_thread
        thread = life_thread(world, revision, blocked=blocked)
        if thread is not None:
            result["life_thread"] = thread
            result["spoken_summary"] = thread["spoken_summary"] + " " + thread["next_question"]
    from .life_extensions import intentions, pregnancy_records
    personal=intentions(world,world.protagonist_id)
    family=[r for r in pregnancy_records(world) if world.protagonist_id in (r["actor_id"],r["partner_id"])]
    if personal:
        result["personal_life_threads"]=personal
    if family:
        result["family_plan_records"]=family[-8:]
    return result


def _year_evidence(world: WorldState, target_id: str, year: int) -> list[dict[str, Any]]:
    if len(world.event_log) > living_relationships.MAX_EVENTS:
        raise ValueError("Relationship evidence limit reached; no game change applied.")
    actor = world.protagonist_id
    parents = FamilyTree.from_graph(world.graph, character_ids=world.characters).parents.get(actor, set())
    evidence = []
    for index in range(len(world.event_log) - 1, -1, -1):
        event = world.event_log[index]
        scope = living_relationships.memory_scope(event, actor, target_id, parents)
        if event.year != year or scope is None:
            continue
        evidence.append({"event_index": index, "year": year, "title": _clip(event.title, 160),
                         "description": event.description[:500], "cause_id": event.cause_id,
                         "scope": scope})
        if len(evidence) == MAX_EXACT_MEMORIES:
            break
    return evidence


def contact_brief(world: WorldState, revision: int, target_id: str, topic: str = "",
                  memory_year: int | None = None, blocked: bool = False) -> dict[str, Any]:
    """Recorded contact facts, beliefs and causal evidence without inferred history."""
    _validate(revision, blocked)
    _identifier(target_id)
    if type(topic) is not str or len(topic) > 200:
        raise ValueError("Choose a short memory topic.")
    if memory_year is not None and (type(memory_year) is not int or not 1800 <= memory_year <= min(world.current_year, 5000)):
        raise ValueError("Choose a recorded year, not a future year.")
    view = living_relationships.scene(world, target_id, topic if memory_year is None else "")
    attitudes = _attitudes(world, target_id)
    if blocked or revision >= 1000:
        view["choices"] = []
        view["invitation_blocker"] = view["shared_goal_participant_blocker"] = "No new decision is available at this saved revision."
    evidence = view["memories"] if memory_year is None else _year_evidence(world, target_id, memory_year)
    evidence = [{**record, "title": _clip(record["title"], 160)} for record in evidence]
    for record in evidence:
        event = world.event_log[record["event_index"]]
        record["origin"] = _clip(event.origin, 120)
    view["name"] = _clip(view["name"], 160)
    view["reply"] = _clip(view["reply"], 800)
    view["belief_about_player"] = {k: v for k, v in view["belief_about_player"].items()
                                   if k in ("warmth", "reliability", "standing", "danger")}
    inward = attitudes["contact_toward_player"]
    if inward is None:
        view["trust"] = None
        view["affection"] = None
    score = (f"Recorded trust is {inward['trust']:g}, affection {inward['affection']:g}."
             if inward else "There is no recorded attitude from this person toward you.")
    if memory_year is None:
        memory_note = "Recent ranked shared or parent-generation records are shown."
    elif evidence:
        memory_note = f"Up to {MAX_EXACT_MEMORIES} recent shared or parent-generation records from {memory_year} are shown; exact year takes priority over topic."
    else:
        memory_note = f"No qualifying shared or parent-generation event is recorded for {memory_year}."
    # Directional history can explain recorded changes, but not every cause
    # of a current score. Only link a record to an actual matching event.
    edge = world.graph.get(target_id, world.protagonist_id)
    changes = []
    if edge is not None:
        for item in reversed(edge.history[-32:]):
            delta = item.get("delta_trust")
            y = item.get("year")
            if type(delta) not in (int, float) or not math.isfinite(delta) or not delta or type(y) is not int or y > world.current_year:
                continue
            index = item.get("event_index")
            linked = None
            if type(index) is int and 0 <= index < len(world.event_log):
                ev = world.event_log[index]
                if ev.year == y and living_relationships.memory_scope(ev, world.protagonist_id, target_id, set()) == "shared_event":
                    linked = index
            # Older relationship entries did not store event indexes. Match
            # exact origin, participants, year and description; ambiguity is
            # left unlinked. An edge delta may be pre-clamp, so use the actual
            # measured value when the source event records one.
            if linked is None and item.get("kind") == living_relationships.ORIGIN:
                matches = [i for i, ev in enumerate(world.event_log)
                           if ev.origin == living_relationships.ORIGIN and ev.year == y
                           and ev.involved == [world.protagonist_id, target_id]
                           and ev.description == item.get("summary")]
                if len(matches) == 1:
                    linked = matches[0]
            actual = world.event_log[linked].impacts.get("trust_delta") if linked is not None else None
            measured = type(actual) in (int, float) and math.isfinite(actual)
            changes.append({"year": y, "delta_trust": round(actual if measured else delta, 2),
                            "delta_kind": "observed_event" if measured else "recorded_edge_input",
                            "kind": _clip(str(item.get("kind", "")), 80),
                            "summary": _clip(str(item.get("summary", "")), 240), "event_index": linked})
            if len(changes) == MAX_EXACT_MEMORIES:
                break
    trust_note = ("These are recent recorded edge inputs or measured event changes, not a complete trust ledger."
                  if changes else "There is no recent recorded trust change that explains this score; do not invent a cause.")
    if edge is not None:
        trust_note += f" Last recorded interaction: {edge.last_interact_year}. The simulation includes idle relationship decay, but no complete per-year ledger proves why the current score changed."
    offered = [a for a in view["choices"] if a["id"] in {"keep_promise", "apologize", "appreciate", "make_promise"}]
    priority = {"keep_promise": 0, "apologize": 1, "appreciate": 2, "make_promise": 3}
    step = min(offered, key=lambda a: priority[a["id"]]) if offered else None
    next_step = {"action": step["id"], "label": step["label"], "evidence": step["evidence"],
                 "note": "Currently offered same-year action. No change until confirmed; future trust or consent is not guaranteed."} if step else None
    goal = world.shared_ambition
    goal_context = {}
    if goal is not None and target_id == goal.current_terms.participant_id and world.protagonist_id == goal.current_terms.protagonist_id:
        term = goal.terms_history[-1]
        # Consent and terms are shared records. Do not present private owner
        # account balances, raw measurement impacts or secret knowledge as NPC beliefs.
        goal_context={"shared_ambition":{"status":goal.status,"terms":term.terms.model_dump(),
            "consents":[c.model_dump() for c in term.consents],"closed_event_index":goal.closed_event_index,
            "note":"Recorded terms and consent only; current private funds are not asserted as NPC knowledge."}}
    return {**view, **goal_context, "revision": revision, "read_only": True, "attitudes": attitudes,
            "memories": evidence, "requested_memory_year": memory_year,
            "memory_note": memory_note, "trust_history": changes, "trust_note": trust_note,
            "next_step": next_step,
            "spoken_summary": f"{view['name']}. {score} {view['reflection']['summary']} {memory_note} "
                              + (f"One available next step: {next_step['label']}. " if next_step else "")
                              + trust_note,
            "certainty": "Memories show recorded participation, not private thoughts or unrecorded motives. "
                         "Beliefs are fictional recorded impressions, not verified historical facts. "
                         "Any reply is a simulated template, not new evidence.",
            "commit_instruction": "Only on explicit player selection, commit an offered relationship action "
                                  "using its exact revision, contact, action and evidence. This does not advance time."}
