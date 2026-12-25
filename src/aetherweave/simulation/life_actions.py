"""Structured, composable player intentions; bounded authority, not free-text edits."""
from __future__ import annotations
from typing import Literal
from aetherweave.simulation import everyday_agency, shared_journeys, life_extensions

Kind = Literal["everyday", "journey", "proposal"]
ACTION = "life_action_decide"
_KEYS = {
    "everyday": {"actions", "budget_cents"},
    "journey": {"target_id", "days", "scope", "mode", "budget_cents"},
    "proposal": {"target_id"},
}
_ACTIONS = {"everyday": "everyday_agency_decide", "journey": "shared_journey_decide",
            "proposal": "marriage_proposal_decide"}


def _check(kind, parameters):
    if type(kind) is not str or kind not in _KEYS or type(parameters) is not dict or set(parameters) != _KEYS[kind]:
        raise ValueError("Choose a supported action kind and its exact documented parameters.")


def catalog(world):
    """Discover available mechanics, including previously supported entry points."""
    available = everyday_agency.status(world)
    return {
        "year": world.current_year,
        "read_only": True,
        "kinds": [
            {"kind": "everyday", "parameters": sorted(_KEYS["everyday"]),
             "description": "Compose ordered self-directed actions across health, leisure, study, work and finances.",
             "availability": available,
             "example": {"actions": [{"kind":"rest","subject":"","minutes":60,"amount_cents":0}], "budget_cents":0},
             "step_contract": ("One everyday plan covers 1–4 steps totaling at most 480 minutes. "
                               "A confirmed plan records all its steps together. If you change your mind, discard the "
                               "preview and request a new one. A local outing is separate. Resolve the "
                               "contact and use preview_living_moment. After any write, refresh the revision "
                               "and preview any remaining request again. Each decision needs its own confirmation. "
                               "Every step requires kind, subject, integer minutes and integer amount_cents. Use the catalog IDs or an allowed plain recreation label. Use amount_cents for debt, exact gift, set_limit or pay_bill. Optional integer day 1–365 on first step only. See availability.contracts for prices, subjects and progress.")},
            {"kind": "journey", "parameters": sorted(_KEYS["journey"]),
             "description": "Preview a fictional trip of 1–30 days, leave, independent participant preferences and exact expenses.",
             "availability": shared_journeys.status(world),
             "parameter_contract":{"target_id":"Exact existing person ID (own ID for solo)", "days":"integer 1–30", "scope":["local","domestic","international"], "mode":["solo","social","date"], "budget_cents":"integer 0–10000000"},
             "example":{"target_id":world.protagonist_id,"days":7,"scope":"international","mode":"solo","budget_cents":500000}},
            {"kind": "proposal", "parameters": sorted(_KEYS["proposal"]),
             "description": "Ask an eligible adult partner to marry; acceptance records engagement, not a wedding.",
             "parameter_contract":{"target_id":"Exact recorded adult partner ID"}},
        ],
        "grounding": {
            "home": "buy_title with exact location, then move_home. A generic asset does not establish ownership.",
            "work": "Ordinary work improves performance with no immediate wages. Preview inventory_count_v1 separately for immediate cash if eligible.",
            "study": "course for a vocational certificate, then apply_job if eligible. project requires employment.",
            "support": available["kind_blockers"]["care_visit"] or "care_visit for time with a willing adult, gift_support for money. Never replace one with the other.",
            "family_planning": "Use family_talk, then a separately confirmed pregnancy_self or pregnancy_partner attempt. Pregnancy uses an explicit fictional gestational role and independent partner response; only a later confirmed annual turn may record birth. No adoption mechanic yet.",
            "romantic_conversation": "Use marriage_talk to invite an adult partner to discuss the future; private_intimacy is a separately consented, non-graphic private event. Neither implies engagement or parenthood. Respect refusal.",
            "household": "Accepted proposal, then wedding, then share_home at your occupied studio. Each invitation has its own answer.",
            "parenting": "Use parent_time or child_learning with your exact recorded minor child ID. Household_work requires a shared household. No automatic custody or relocation.",
            "intentions": "Set or clear a confirmed personal intention: career, health, savings, family or relationship. Status shows measured baseline and present value; no guarantee.",
            "bills": "set_limit for all personal plans this year, pay_bill for exact invoice cents, budget_cents for this plan only.",
            "clarify": "Resolve names, amounts, scope and timing before preview. Distinguish missing mechanics, blocked prerequisites and a participant declining."
        },
        "existing_routes": [
            {"intent":"divorce or end partnership","preview":"preview_relationship_journey (withdraw, check divorce flag)","commit":"relationship_journey_decide"},
            {"intent":"annual change or education/career progression","preview":"year_plan or voice_plan","commit":"play_planned_year"},
            {"intent":"specific relationship or family interaction","preview":"relationship_scene","commit":"relationship_interact"},
            {"intent":"specific local outing with known contact","preview":"preview_living_moment","commit":"living_moment_decide"},
            {"intent":"dating invitation or serious commitment","preview":"preview_relationship_journey","commit":"relationship_journey_decide"},
            {"intent":"shared home-readiness agreement","preview":"preview_shared_ambition","commit":"shared_ambition_propose / shared_ambition_decide"},
        ],
        "instruction": "Translate natural-language intentions into one or more actual eligible mechanics. Explain the exact result and ask confirmation before every write. If none directly meets the intent, explain the missing mechanic and offer only genuine alternatives; do not invent outcomes, silently substitute, or advance a year.",
    }


def preferences(world, target_id, scope):
    return shared_journeys.preferences(world, target_id, scope)


def preview(world, kind, parameters):
    _check(kind, parameters)
    if kind == "everyday":
        result = everyday_agency.preview(world, **parameters)
    elif kind == "journey":
        result = shared_journeys.preview(world, **parameters)
    else:
        result = shared_journeys.preview_proposal(world, **parameters)
    instruction = "Ask for explicit confirmation of this exact outcome, budget, participant and digest. No fictional year advances."
    if kind == "journey" and parameters["mode"] == "solo":
        result["note"] = "Solo estimate only. No booking, charge or calendar change on preview."
        if result["response"] != "accept":
            instruction = "Explain why this trip cannot proceed. Do not commit. Ask before previewing a different trip."
    if kind == "journey" and result["reason"] == "low_trust":
        result["note"] = ("Confirming records a refusal only. No trip, leave or spending. "
                          "Do not ask this person to travel again this year.")
    if kind == "everyday" and any(o["kind"] == "care_visit" and o["response"] == "decline"
                                  for o in result["outcomes"]):
        result["note"] = ("Confirming uses your scheduled time even for declined care. "
                          "No visit together is recorded for a refusal. Do not repeat it this year.")
    if kind == "everyday" and any(step["kind"] in {"work", "apply_job", "project"} for step in result["actions"]):
        result["pay_timing"] = "No cash from salaried work now. Annual settlement uses the job and attendance then in force."
    return {**result, "kind": kind, "parameters": parameters, "read_only": True,
            "instruction": instruction}


def decide(world, kind, parameters, offer_digest):
    _check(kind, parameters)
    if kind == "everyday":
        return everyday_agency.decide(world, **parameters, offer_digest=offer_digest)
    if kind == "journey":
        return shared_journeys.decide(world, **parameters, offer_digest=offer_digest)
    return shared_journeys.decide_proposal(world, **parameters, offer_digest=offer_digest)


def response_links(world, start, kind, parameters):
    """Project only the just-validated append. Care responses are step effects,
    never NPC-authored speech. A journey response can be a system constraint.
    """
    if kind == "proposal":
        return []
    events = world.event_log
    if not 0 <= start <= len(events) - 2:
        raise ValueError("Missing action evidence.")
    if kind == "journey":
        shared_journeys.validate_committed_world(world)
        request, reply = events[start], events[start + 1]
        expected = [world.protagonist_id]
        if parameters["mode"] != "solo":
            expected.append(parameters["target_id"])
        completed = reply.tags[7] == "accept"
        if (request.actor_id != world.protagonist_id or reply.cause_id != start
                or request.involved != expected or request.origin != shared_journeys.ORIGIN
                or request.tags[3] != parameters["mode"] or request.tags[5] != str(parameters["days"])
                or request.tags[9] != parameters["scope"]
                or request.tags[:3] != ["shared_journey", "travel", "request"]
                or len(events) != start + 2 + int(completed)):
            raise ValueError("Journey receipt lacks a matching response.")
        return [{"activity": "travel", "request_index": start, "response_index": start + 1,
                 "responder_id": reply.actor_id, "response": reply.tags[7], "reason": reply.tags[8],
                 "completion_index": start + 2 if completed else None}]
    if (kind != "everyday" or len(events) != start + len(parameters["actions"]) + 2
            or everyday_agency._parse_header(events[start])[4] != parameters):
        raise ValueError("Care receipt differs from the confirmed plan.")
    links = []
    for index, step in enumerate(parameters["actions"], start + 1):
        if step["kind"] != "care_visit":
            continue
        event = events[index]
        actor = world.protagonist_id
        if (event.actor_id != actor or event.involved != [actor, step["subject"]]
                or event.tags != everyday_agency._header_tags("step", step, events[start].tags[3])
                or event.cause_id != index - 1 or event.impacts["minutes"] != step["minutes"]
                or event.impacts.get("accepted") not in (0., 1.)):
            raise ValueError("Care receipt lacks a matching response.")
        links.append({"activity": "care_visit", "request_index": start, "response_index": index,
                      "recipient_id": step["subject"], "scheduled_minutes": step["minutes"],
                      "response": "accept" if event.impacts["accepted"] else "decline"})
    return links


def validate_committed_world(world):
    everyday_agency.validate_committed_world(world)
    shared_journeys.validate_committed_world(world)
    life_extensions.validate(world)


def verify_transition(before, after, action, args):
    if action == ACTION:
        k, p = args["kind"], args["parameters"]
        _check(k, p)
        actual = _ACTIONS[k]
        actual_args = {**p, "offer_digest": args["offer_digest"]}
    else:
        actual, actual_args = action, args
    everyday_agency.verify_transition(before, after, actual, actual_args)
    shared_journeys.verify_transition(before, after, actual, actual_args)
    life_extensions.verify_transition(before,after,action)
