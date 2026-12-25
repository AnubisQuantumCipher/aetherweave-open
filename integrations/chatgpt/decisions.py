"""One set of game mutations for memory, SQLite, signed runner and Pyodide."""
from typing import Any, Annotated, Literal
from pydantic import Field
from aetherweave import authority
from aetherweave.authority import require
from continuity import Paused, callback_index
from aetherweave.models import ActionIntent, WorldState
from aetherweave.simulation.actions import CUSTOM_SENTINEL, derive_options
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation import living_relationships as relationships
from aetherweave.simulation import year_plan as planning
from aetherweave.simulation.life_journal import year_summary
from aetherweave.simulation import ambient_life as ambient
from continuity import MAX_PAUSED, Life, Session, advance_favor, offer_card, resolve_favor, schedule_favor
from legacy import eligible_heirs, open_legacy, resolve_legacy, validate_legacy
Revision = Annotated[int, Field(strict=True, ge=1, le=1000)]
Seed = Annotated[int, Field(strict=True, ge=0, le=999_999)]
GoalCents = Annotated[int, Field(strict=True, ge=0, le=10**12)]
GoalYear = Annotated[int, Field(strict=True, ge=1800, le=5000)]
GoalDigest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
GOAL_ACTIONS = {"shared_ambition_propose", "shared_ambition_decide"}
JOURNEY_ACTION = "relationship_journey_decide"
AGENCY_ACTION = "npc_agency_enable"
MOMENT_ACTION = "living_moment_decide"
LIFE_ACTION = "life_action_decide"


class DecisionRefused(ValueError):
    """An explicit user-domain refusal before a decision can commit."""


def _actions(world: WorldState) -> dict[str, ActionIntent]:
    if world.protagonist().death_year is not None:
        return {}
    # Compute eligible future choices under the corrected rules without changing the saved world.
    future = world.model_copy(deep=True) if world.schema_version == 1 else world
    if future is not world:
        future.schema_version = 2
    return {opt.category: opt for opt in derive_options(
        future, world.current_year - world.protagonist().birth_year
    ) if opt.description != CUSTOM_SENTINEL}


def _card(state: Session) -> dict[str, Any]:
    world = state.world
    if world is None:
        return {"stage": "start"}
    person = world.protagonist()
    year = world.current_year
    if state.legacy is not None:
        validate_legacy(world, state.legacy)
    favor = state.favor
    stage = ("ended" if person.death_year is not None else "legacy" if state.legacy is not None
             else "favor" if favor is not None and favor.offered else "playing")
    result = {
        "stage": stage, "revision": state.revision, "name": person.name, "year": year,
        "age": (year if person.death_year is None else person.death_year) - person.birth_year,
        "story": state.story,
        "ruleset_version": world.schema_version,
        "next_year_ruleset": 2,
        "ruleset_notice": ("The next explicitly committed year uses corrected rules v2; prior records stay unchanged."
                           if world.schema_version == 1 else "Corrected rules v2."),
        "can_start_new": len(state.paused) < MAX_PAUSED and state.revision < 1000,
        "paused": [{"slot": slot, "name": life.world.protagonist().name,
                    "year": life.world.current_year} for slot, life in state.paused.items()
                   if life.world is not None],
        "legacy": state.legacy.card() if state.legacy is not None else None,
        "favor": offer_card(world, favor) if stage == "favor" and favor is not None else None,
        "choices": [{"id": key, "label": opt.description, "intensity": round(opt.intensity, 2)}
                    for key, opt in _actions(world).items()] if stage == "playing" else [],
        "heirs": [{"id": child.id, "name": child.name, "age": year-child.birth_year}
                 for child in eligible_heirs(world)] if stage == "ended" else [],
    }
    goal=world.shared_ambition
    if goal is not None:
        terms=goal.current_terms
        latest=goal.measurements[-1] if goal.measurements else None
        result["shared_ambition"]={"status":goal.status,"participant_name":world.characters[terms.participant_id].name,
            "participant_id":terms.participant_id,"combined_target_cents":terms.combined_target_cents,
            "latest_measured_combined_ready_cents":None if latest is None else latest.protagonist_ready_cents+latest.participant_ready_cents,
            "latest_measurement_year":None if latest is None else latest.year,
            "latest_measurement_event_index":None if latest is None else latest.event_index,
            "note":"Read shared_ambition_status for actual current balances, exact terms and evidence; past measurement is not current compliance."}
    from aetherweave.simulation.personal_contracts import stage as union_stage,union_record,household
    j=world.relationship_journey
    record=union_record(world,j)
    if j is not None and (not record or j.protagonist_id==person.id):
        result["relationship_journey"] = {"stage":union_stage(world,j),"participant_id":j.participant_id,
            "participant_name":world.characters[j.participant_id].name,
            "note":"Read relationship_journey_status for recorded choices and evidence; individual finances stay separate."}
    if record and j.protagonist_id==person.id:
        result["relationship_journey"]["union"]=record
        result["household"]=household(world,person.id)
    if world.npc_agency is not None:
        result["npc_agency"] = {"enabled": True, "note": "Read npc_agency_status for recorded independent goals and initiatives."}
    return result


def _current(state: Session, revision: int) -> WorldState:
    if state.world is None:
        raise DecisionRefused("Start a life first.")
    if revision != state.revision:
        raise DecisionRefused(
            f"REVISION_CONFLICT: the card is out of date. Offered revision {revision}, "
            f"saved revision {state.revision}. Read fresh choices and confirm again. "
            "Never retry automatically."
        )
    if state.revision >= 1000:
        raise DecisionRefused("This playtest has reached its turn limit.")
    return state.world



def _start_life(state, next_revision, seed: Seed = 42) -> dict[str, Any]:
    """Start one fictional life, or return the existing life without resetting it."""
    if state.world is None:
        state.world = create_initial_world(seed, canonical_money=True)
        state.revision = next_revision
        state.story = "A new life begins. What will you do with this year?"
    return _card(state)


def _new_life(state, next_revision, revision: Revision, seed: Seed | None = None) -> dict[str, Any]:
    """Only on explicit request for a new life, pause this life and start another."""
    world = _current(state, revision)
    if len(state.paused) >= MAX_PAUSED:
        raise DecisionRefused("All saves are occupied. Resume a saved life.")
    used = {world.seed} | {life.world.seed for life in state.paused.values()
                           if life.world is not None}
    if seed is None:
        for step in range(1, MAX_PAUSED + 3):
            candidate = (world.seed + step) % 1_000_000
            if candidate not in used:
                seed = candidate
                break
        if seed is None:
            raise DecisionRefused("No unused seed found.")
    if seed in used:
        raise DecisionRefused("That seed is already in use. Resume its life instead.")
    state.switch(Life(world=create_initial_world(seed, canonical_money=True),
                      story="A new life begins. What will you do with this year?"), next_revision=next_revision)
    return _card(state)


def _resume_life(state, next_revision, revision: Revision, slot: Revision) -> dict[str, Any]:
    """On explicit request, swap the active life with a paused slot from the current card."""
    _current(state, revision)
    if slot not in state.paused:
        raise DecisionRefused("Choose a paused life from the current card.")
    state.switch(state.paused[slot], slot, next_revision=next_revision)
    return _card(state)


def _play_one_year(state, next_revision, revision: Revision, choice_id: str) -> dict[str, Any]:
    """On explicit request, advance exactly one fictional year using a listed choice or 'drift'."""
    world = _current(state, revision)
    if world.protagonist().death_year is not None:
        raise DecisionRefused("This life has ended. Choose an eligible heir if one exists.")
    if state.legacy is not None or (state.favor is not None and state.favor.offered):
        raise DecisionRefused("Resolve the pending family decision before advancing time.")
    choices = _actions(world)
    if choice_id != "drift" and choice_id not in choices:
        raise DecisionRefused("That choice is not on the current card. No year advanced. "
                              "Read year_plan for current options and confirm only a new explicit selection.")
    staged = world.model_copy(deep=True)
    staged.schema_version = 2
    result = default_director(staged).run_year(choices.get(choice_id))
    state.favor = advance_favor(staged, state.favor)
    state.world, state.revision, state.story = staged, next_revision, result.narrative
    if state.favor is not None and state.favor.offered:
        state.story += " A sibling remembers your help and has made an offer."
    return {**_card(state), "year_summary": year_summary(world, staged, next_revision)}


def _continue_as_heir(state, next_revision, revision: Revision, heir_id: str) -> dict[str, Any]:
    """After death, continue as a living child and open the inheritance scene."""
    staged = _current(state, revision).model_copy(deep=True)
    state.legacy = open_legacy(staged, heir_id)
    state.world, state.revision, state.favor = staged, next_revision, None
    state.story = f"You now play as {staged.protagonist().name}. The world continues."
    return _card(state)


def _choose_legacy(state, next_revision, revision: Revision, choice_id: str) -> dict[str, Any]:
    """Resolve the fictional inheritance once, without advancing time."""
    staged = _current(state, revision).model_copy(deep=True)
    if state.legacy is None:
        raise DecisionRefused("There is no pending legacy decision.")
    state.story = resolve_legacy(staged, state.legacy, choice_id)
    state.favor = schedule_favor(staged, state.legacy) if choice_id == "share" else None
    state.world, state.revision, state.legacy = staged, next_revision, None
    return _card(state)


def _answer_family_offer(state, next_revision, revision: Revision, choice_id: str) -> dict[str, Any]:
    """Accept or decline the fictional sibling offer only on the player's explicit choice."""
    staged = _current(state, revision).model_copy(deep=True)
    if state.favor is None:
        raise DecisionRefused("There is no pending offer.")
    state.story = resolve_favor(staged, state.favor, choice_id)
    state.world, state.revision, state.favor = staged, next_revision, None
    return _card(state)


def _open_sibling_offer(state, target_id):
    """Expose only a current modeled response with its matching callback and cause."""
    world, favor = state.world, state.favor
    if (not favor or not favor.offered or favor.sibling_id != target_id or state.legacy
            or state.revision >= 1000 or not 0 <= favor.cause < len(world.event_log)):
        return None
    index = callback_index(world, favor)
    if index is None:
        return None
    card = offer_card(world, favor)
    return {"tool": "answer_family_offer", "event_index": index, "cause_index": favor.cause,
            "cents": card["cents"], "choices": card["choices"], "revision": state.revision,
            "note": "Recorded offer only. No money has moved. The player must explicitly accept or decline."}


def contact_read(state, target_id, topic, *, brief=False, memory_year=None):
    from aetherweave.simulation import conversational

    blocked = state.revision >= 1000 or state.legacy is not None or bool(state.favor and state.favor.offered)
    if brief:
        result = conversational.contact_brief(state.world, state.revision, target_id, topic,
                                              memory_year, blocked=blocked)
    else:
        result = relationships.scene(state.world, target_id, topic)
        result.update(revision=state.revision, read_only=True)
        if blocked:
            conversational.block_contact_choices(result)
    if not topic.strip() and memory_year is None:
        offer = _open_sibling_offer(state, target_id)
        if offer:
            result["npc_offer"] = offer
            note = (f"Open family offer #{offer['event_index']} for ${offer['cents']/100:,.2f} "
                    f"from the inheritance decision #{offer['cause_index']}. {offer['note']}")
            result["topic_note"] = note
            if brief:
                result["spoken_summary"] += " " + note
    return result


def _relationship_interact(state, next_revision, revision: Revision, target_id: str, action: str,
                            evidence: int | None = None) -> dict[str, Any]:
    """Only on explicit player choice, commit one offered relationship action. No year advances."""
    world = _current(state, revision)
    if state.legacy is not None or (state.favor is not None and state.favor.offered):
        raise DecisionRefused("Resolve the pending family decision first.")
    staged = world.model_copy(deep=True)
    try:
        event = relationships.interact(staged, target_id, action, evidence)
    except ValueError as exc:
        raise DecisionRefused(str(exc)) from exc
    state.world, state.revision, state.story = staged, next_revision, event.description
    return {**_card(state), "relationship_receipt": {
        "event_index": len(staged.event_log) - 1, "year": event.year,
        "target_id": target_id, "action": action, "cause_id": event.cause_id,
        "impacts": dict(event.impacts), "note": "Recorded changes only. No future agreement implied."}}


def _play_planned_year(state, next_revision, revision: Revision, plan_id: Annotated[str, Field(max_length=80)]) -> dict[str, Any]:
    """On explicit player choice, execute one offered year plan, advancing exactly one fictional year.
    Require the exact plan ID and revision returned by year_plan; no free-text mutation.
    """
    world = _current(state, revision)
    if state.legacy is not None or (state.favor is not None and state.favor.offered):
        raise DecisionRefused("Resolve the pending family decision before advancing time.")
    staged = world.model_copy(deep=True)
    staged.schema_version = 2
    try:
        result, receipt = planning.run(staged, plan_id)
    except planning.UnavailablePlan as exc:
        raise DecisionRefused(str(exc)) from exc
    state.favor = advance_favor(staged, state.favor)
    state.world, state.revision, state.story = staged, next_revision, result.narrative
    if state.favor is not None and state.favor.offered:
        state.story += " A sibling remembers your help and has made an offer."
    return {**_card(state), "plan_receipt": receipt,
            "year_summary": year_summary(world, staged, next_revision)}


def shared_ambition_status_for(state: Session) -> dict[str, Any]:
    """A compact canonical rejoin projection; no world writes or fabricated facts."""
    world = state.world
    if world is None:
        return {"stage":"start", "revision":0, "goal":None, "choices":[]}
    from aetherweave.simulation import shared_ambitions as ambition
    ambition.validate_committed_world(world)
    goal = world.shared_ambition
    blocked = state.revision >= 1000 or _card(state)["stage"] != "playing"
    if goal is None:
        return {"stage":"unstarted", "revision":state.revision, "year":world.current_year,
                "goal":None, "choices":[] if blocked else ["preview_shared_ambition"],
                "note":"No shared ambition is recorded. A known living adult may consider a proposal; no relationship status is implied."}
    terms = goal.current_terms
    result = {"stage":goal.status, "revision":state.revision, "year":world.current_year,
              "goal":goal.model_dump(), "terms_digest":terms.digest(), "choices":[],
              "participant_name":world.characters[terms.participant_id].name,
              "protagonist_name":world.characters[terms.protagonist_id].name,
              "review_due":goal.status=="active" and world.current_year>=terms.review_year,
              "note":"Fictional home-readiness agreement; no joint account, purchase, legal ownership or guaranteed outcome."}
    if not blocked and terms.protagonist_id == world.protagonist_id:
        if goal.status == "countered": result["choices"] = ["confirm_counter", "withdraw"]
        elif goal.status == "active": result["choices"] = ["withdraw", "preview_shared_ambition"]
    # Historical achievement is not a claim of continued compliance. Return
    # current actual owned stocks only when both people still exist and live.
    p = world.characters.get(terms.protagonist_id); n = world.characters.get(terms.participant_id)
    if p is not None and n is not None and p.death_year is None and n.death_year is None:
        pc=p.finances.cents("liquid_savings"); nc=n.finances.cents("liquid_savings")
        pd=p.finances.cents("debt_principal"); nd=n.finances.cents("debt_principal")
        pr=min(terms.protagonist_target_cents,max(0,pc-terms.protagonist_reserve_cents))
        nr=min(terms.participant_target_cents,max(0,nc-terms.participant_reserve_cents))
        result["current_readiness"]={"protagonist_ready_cents":pr,"participant_ready_cents":nr,
           "combined_ready_cents":pr+nr,"currently_compliant":pr+nr==terms.combined_target_cents and pd==nd==0,
           "basis":"Current owned balances after respective reserve; not earmarked or jointly owned funds."}
    thread = ambition.life_thread(world, state.revision, blocked=blocked)
    if thread is not None:
        result["life_thread"] = thread
    return result


def shared_ambition_preview_for(state: Session, target_id: str, *, protagonist_target_cents: GoalCents,
                                participant_target_cents: GoalCents, protagonist_reserve_cents: GoalCents,
                                participant_reserve_cents: GoalCents, review_year: GoalYear, deadline_year: GoalYear, guardrail: Literal["", "protect_stress", "protect_savings"] | None = None) -> dict[str, Any]:
    world = state.world
    if world is None or state.revision >= 1000 or _card(state)["stage"] != "playing":
        raise DecisionRefused("No shared ambition is available in this stage or at this capacity.")
    from aetherweave.simulation import shared_ambitions as ambition
    ambition.validate_committed_world(world)
    terms=ambition.make_terms(world,target_id,protagonist_target_cents=protagonist_target_cents,
                              participant_target_cents=participant_target_cents,
                              protagonist_reserve_cents=protagonist_reserve_cents,
                              participant_reserve_cents=participant_reserve_cents,
                              review_year=review_year,deadline_year=deadline_year,guardrail=guardrail)
    return {"revision":state.revision,"year":world.current_year,**ambition.preview(world,terms),
            "participant_name": world.characters[target_id].name,
            "note":"Preview only: no agreement, money movement, dating or time advancement until an explicit confirmed commit."}


def _shared_ambition_propose(state, next_revision, revision: Revision, target_id: str,
                               protagonist_target_cents: GoalCents, participant_target_cents: GoalCents,
                               protagonist_reserve_cents: GoalCents, participant_reserve_cents: GoalCents,
                               review_year: GoalYear, deadline_year: GoalYear, offer_digest: GoalDigest, guardrail: Literal["", "protect_stress", "protect_savings"] | None = None) -> dict[str, Any]:
    from aetherweave.simulation import shared_ambitions as ambition
    staged = _current(state, revision).model_copy(deep=True)
    try:
        terms = ambition.make_terms(staged, target_id, protagonist_target_cents=protagonist_target_cents,
                                    participant_target_cents=participant_target_cents,
                                    protagonist_reserve_cents=protagonist_reserve_cents,
                                    participant_reserve_cents=participant_reserve_cents,
                                    review_year=review_year, deadline_year=deadline_year, guardrail=guardrail)
        ambition.propose(staged, terms, offer_digest)
    except ValueError as exc:
        raise DecisionRefused(str(exc)) from exc
    state.world, state.revision = staged, next_revision
    state.story = staged.event_log[-1].description
    return _card(state)


def _shared_ambition_decide(state, next_revision, revision: Revision, decision: str,
                            terms_digest: GoalDigest) -> dict[str, Any]:
    from aetherweave.simulation import shared_ambitions as ambition
    staged = _current(state, revision).model_copy(deep=True)
    try:
        if decision == "confirm_counter":
            ambition.confirm_counter(staged, terms_digest)
        elif decision == "withdraw":
            ambition.withdraw(staged, terms_digest)
        else:
            raise ValueError("Unknown shared-ambition decision")
    except ValueError as exc:
        raise DecisionRefused(str(exc)) from exc
    state.world, state.revision = staged, next_revision
    state.story = staged.event_log[-1].description
    return _card(state)


def relationship_journey_status_for(state: Session) -> dict[str, Any]:
    from aetherweave.simulation import relationship_journey as journey
    if state.world is None:
        return {"stage":"start","revision":0,"journey":None,"choices":[]}
    result = {"revision":state.revision,"year":state.world.current_year,**journey.status(state.world)}
    if state.revision >= 1000 or _card(state)["stage"] != "playing":
        result["choices"] = []
        for contact in result.get("invitation_contacts", []):
            contact["eligible"] = False
            contact["reason"] = "No new decision is available at this saved revision."
    return result


def relationship_journey_preview_for(state: Session, target_id: str, action: str) -> dict[str, Any]:
    from aetherweave.simulation import relationship_journey as journey
    world = _current(state, state.revision)
    if _card(state)["stage"] != "playing":
        raise DecisionRefused("Resolve the pending family decision first.")
    return {"revision":state.revision, "participant_name":world.characters[target_id].name if target_id in world.characters else None,
            **journey.preview(world, target_id, action)}


def _relationship_journey_decide(state, next_revision, revision: Revision, target_id: str,
                                 step: str, offer_digest: GoalDigest) -> dict[str, Any]:
    """Apply one explicitly confirmed same-year fictional relationship choice."""
    from aetherweave.simulation import relationship_journey as journey
    staged = _current(state, revision).model_copy(deep=True)
    try:
        event = journey.decide(staged, target_id, step, offer_digest)
    except ValueError as exc:
        raise DecisionRefused(str(exc)) from exc
    state.world, state.revision, state.story = staged, next_revision, event.description
    return _card(state)


def npc_agency_status_for(state: Session, target_id: str | None = None) -> dict[str, Any]:
    from aetherweave.simulation import npc_agency as agency
    if state.world is None:
        return {"stage": "start", "revision": 0, "enabled": False, "goals": [], "can_enable": False}
    result = agency.status(state.world, target_id)
    result.update(revision=state.revision, year=state.world.current_year, can_enable=False)
    if not result["enabled"] and _card(state)["stage"] == "playing" and state.revision < 1000:
        staged = state.world.model_copy(deep=True)
        try:
            agency.activate(staged)
        except ValueError:
            pass
        else:
            result["can_enable"] = True
    return result


def _npc_agency_enable(state, next_revision, revision: Revision) -> dict[str, Any]:
    """Explicit same-year activation; NPCs select their own modeled goals."""
    from aetherweave.simulation import npc_agency as agency
    if _card(state)["stage"] != "playing":
        raise DecisionRefused("Resolve pending family decisions first.")
    staged = _current(state, revision).model_copy(deep=True)
    try:
        events = agency.activate(staged)
    except ValueError as exc:
        raise DecisionRefused(str(exc)) from exc
    state.world, state.revision = staged, next_revision
    state.story = " ".join(e.description for e in events)
    return _card(state)


def living_moment_status_for(state):
    from aetherweave.simulation import living_moments as moments
    if state.world is None:
        return {"stage":"start","revision":0,"recent":[]}
    from aetherweave.simulation.life_guide import due_promises
    due = due_promises(state.world) if (state.revision < 1000 and not state.legacy
                                       and not (state.favor and state.favor.offered)) else []
    return {**moments.status(state.world),"revision":state.revision,
            **({"due_promises": due} if due else {})}


def _solo_study(state):
    """Advice only. The exact everyday preview and commit recheck the full plan."""
    from aetherweave.simulation import everyday_agency as agency, personal_contracts

    world = state.world
    person = world.protagonist()
    if (world.current_year - person.birth_year < 18 or state.revision >= 1000
            or world.schema_version != 2 or len(world.event_log) + 3 > agency.MAX_EVENTS
            or getattr(world, "_historical_money_replay", False)
            or agency._activity_blocker(world, "study")):
        return None
    count, minutes = agency._totals(world, person.id, world.current_year)
    if (count >= agency.MAX_PLANS or minutes + 60 > agency.MAX_YEAR_MINUTES
            or personal_contracts.calendar(world, person.id) >= 365):
        return None
    step = {"kind": "study", "minutes": 60, "subject": "", "amount_cents": 0}
    return {"kind": "everyday", "parameters": {"actions": [step], "budget_cents": 0}}


def _study_options(state):
    """Both routes remain player initiated. No preselection or willingness ranking."""
    from aetherweave.simulation import living_moments as moments

    world = state.world
    solo = _solo_study(state)
    if world.current_year - world.protagonist().birth_year < 18:
        return None
    refused = moments.outing_refusals(world)
    contacts = []
    for person in relationships.contacts(world):
        target = person["id"]
        if not person["alive"] or person["age"] < 18 or target in refused:
            continue
        try:
            moments._participants(world, target, "social")
        except ValueError:
            continue
        contacts.append({"target_id": target, "name": person["name"][:160], "age": person["age"]})
    if not solo and not contacts:
        return None
    return {"actor_id": world.protagonist_id, "solo": solo, "contacts": contacts,
            "social": {"activities": ["study"], "mode": "social", "budget_cents": 0},
            "note": "Both options are free and take 60 minutes if completed. Solo study uses an everyday "
                    "activity day and can build human capital. Studying together uses an outing proposal "
                    "and grants no course credit. These are known adults, not confirmed study partners. "
                    "Choose one person for preview_living_moment or use preview_life_action for solo study. "
                    "Confirm one exact preview separately. Never substitute or try the next person automatically."}


def living_moment_preview_for(state, target_id, activities, mode, budget_cents):
    from aetherweave.simulation import living_moments as moments
    world = _current(state, state.revision)
    if _card(state)["stage"] != "playing":
        raise DecisionRefused("Resolve the current family decision first.")
    try:
        result = {**moments.preview(world,target_id,activities,mode,budget_cents),"revision":state.revision}
    except moments.OutingContextError as exc:
        raise DecisionRefused(str(exc)) from exc
    if mode == "social" and activities == ["study"]:
        solo = _solo_study(state)
        if solo:
            result["solo_study_v1"] = solo
            result["note"] += (" To study alone instead, leave this preview and use preview_life_action "
                               "for a separate free 60-minute activity day. No invitation will be recorded.")
    if result["response"] in ("decline", "alternative"):
        result.update(predicted_spend_cents=0, predicted_outing_minutes=0)
    if result["response"] == "alternative":
        result["note"] = (
            "Prediction only. Recording this suggestion uses one proposal and no money or outing time. "
            "Neither outing happens. Leave the preview to cancel. If you want the suggested activity, "
            "use preview_living_moment again at the current revision. Confirm only if you choose that new plan.")
    if result["response"] == "decline":
        scene = contact_read(state, target_id, "")
        actions = {choice["id"]: choice for choice in scene["choices"]}
        for key in ("close_promise", "apologize", "appreciate"):
            if key in actions:
                result["contact_option"] = {
                    "tool": "inspect_contact", "target_id": target_id, "choice": actions[key],
                    "note": "You can leave this preview without sending an invitation. "
                            "This separate choice is free and takes no year. It cannot secure agreement."}
                break
    return result


def _living_moment_decide(state,next_revision,revision,target_id,activities,mode,budget_cents,offer_digest):
    from aetherweave.simulation import living_moments as moments
    staged = _current(state, revision).model_copy(deep=True)
    try:
        event = moments.decide(staged,target_id,activities,mode,budget_cents,offer_digest)
    except ValueError as exc:
        raise DecisionRefused(str(exc)) from exc
    state.world,state.revision,state.story=staged,next_revision,event.description
    return {**_card(state),"moment_receipt":{"event_index":len(staged.event_log)-1,
                "response":event.tags[5],"phase":event.tags[1],"impacts":event.impacts,"description":event.description}}


def _studio_comparison(state: Session, available: dict) -> dict | None:
    """Three advisory estimates. No choices, digests, reservations or payments."""
    from aetherweave.models.money import checked

    world = state.world
    if (world.schema_version != 2 or state.revision >= 1000 or
            _card(state)["stage"] != "playing" or
            available["kind_blockers"]["buy_title"] or available["kind_blockers"]["move_home"]):
        return None
    ledger = available["contracts"]
    rules = ledger["rules"]
    limit = ledger["plan_limit_cents"]
    remaining = None if limit is None else checked(limit - ledger["plan_spending_cents"])
    cash = checked(world.protagonist().finances.cents("liquid_savings"))
    rows = []
    for kinds in (("buy_title",), ("buy_title", "move_home"), ("move_home",)):
        cost = checked(sum(checked(rules[k]["fixed_cents"]) for k in kinds))
        minutes = sum(rules[k]["minimum_minutes"] for k in kinds)
        blocker = None
        if "move_home" in kinds and ledger["housemate_id"] is not None:
            blocker = "A shared move requires a separate agreement."
        elif ledger["day_used_through"] >= 365 or not available["remaining_plans"]:
            blocker = "No activity day or plan remains this year."
        elif minutes > min(available["remaining_activity_minutes"], available["maximum_plan_minutes"]):
            blocker = "Insufficient activity minutes."
        rows.append({
            "steps": list(kinds), "cost_cents": cost, "minutes": minutes,
            "cash_gap_cents": max(0, cost - cash),
            "limit_gap_cents": None if remaining is None else max(0, cost - remaining),
            "blocker": blocker,
        })
    return {
        "cash_cents": cash, "limit_remaining_cents": remaining, "estimates": rows,
        "note": ("Estimates only. Buy at an untitled location. Move to an owned, unoccupied "
                 "studio or buy and move at the same location. Use only personal cash. "
                 "Room rental is separate. No roommate contracts. Preview the exact steps before confirmation."),
    }


def life_action_catalog_for(state):
    from aetherweave.simulation import life_actions
    if state.world is None:
        return {"stage":"start","revision":0,"kinds":[]}
    from aetherweave.simulation import reading_hour as reading
    catalog = life_actions.catalog(state.world)
    everyday = next(k["availability"] for k in catalog["kinds"] if k["kind"] == "everyday")
    if state.world.schema_version != 2 or state.revision >= 1000 or _card(state)["stage"] != "playing":
        from aetherweave.simulation.rental import KINDS
        for key in (*KINDS, reading.KIND):
            everyday["kind_blockers"][key] = "A current playable life with decision capacity is required."
    else:
        if everyday["kind_blockers"][reading.KIND] is None:
            catalog[reading.KIND] = {"kind": "everyday", "note": reading.NOTE,
                                     "parameters": {"actions": [reading.step()], "budget_cents": 0}}
        from aetherweave.simulation.everyday_agency import career_guide
        career_guide(state.world, state.revision, everyday)
        study = _study_options(state)
        if study:
            catalog["study_options_v1"] = study
    comparison = _studio_comparison(state, everyday)
    if comparison is not None:
        everyday["studio_comparison"] = comparison
    return {**catalog, "revision": state.revision}


def travel_preferences_for(state,target_id,scope):
    from aetherweave.simulation import life_actions
    if state.world is None:
        raise DecisionRefused("Start a life first.")
    return {**life_actions.preferences(state.world,target_id,scope),"revision":state.revision}


def life_action_preview_for(state,kind,parameters):
    from aetherweave.simulation import life_actions
    world=_current(state,state.revision)
    if _card(state)["stage"]!="playing":
        raise DecisionRefused("Resolve the current family decision first.")
    try:
        result = life_actions.preview(world,kind,parameters)
    except ValueError as exc:
        raise DecisionRefused(str(exc)) from exc
    return {**result,"revision":state.revision}


def _life_action_decide(state,next_revision,revision,kind,parameters,offer_digest):
    from aetherweave.simulation import life_actions
    if _card(state)["stage"]!="playing":
        raise DecisionRefused("Resolve the current family decision first.")
    staged=_current(state,revision).model_copy(deep=True)
    try:
        event=life_actions.decide(staged,kind,parameters,offer_digest)
        links = life_actions.response_links(staged, len(state.world.event_log), kind, parameters)
    except ValueError as exc:
        raise DecisionRefused(str(exc)) from exc
    extra = {"responses": links} if links else {}
    if kind == "everyday":
        from aetherweave.simulation import personal_contracts, rental, reading_hour as reading
        if parameters["actions"][0]["kind"] == reading.KIND:
            extra[reading.KIND] = reading.receipt(staged, staged.reading_hours_v1[-1], settled=True)
        if parameters["actions"][0]["kind"] == personal_contracts.COUNT:
            extra[personal_contracts.COUNT] = personal_contracts.count_receipt(
                state.world, staged, len(staged.event_log) - 2, settled=True)
        if parameters["actions"][0]["kind"] in rental.KINDS:
            ledger = personal_contracts.Ledger(staged, staged.protagonist_id)
            extra["room_v1"] = rental.receipt(state.world, staged, ledger, int(event.impacts["spent_cents"]))
    state.world,state.revision,state.story=staged,next_revision,event.description
    return {**_card(state),"life_action_receipt":{**extra,"kind":kind,"event_index":len(staged.event_log)-1,
                "title":event.title,"tags":event.tags,"impacts":event.impacts,"description":event.description}}


def _ambient_transition(state, next_revision, revision: Revision, mode: ambient.Mode, authoritative_now: int) -> dict[str, Any]:
    """Internal host-clock operation; never pass a client-supplied clock."""
    world = _current(state, revision)
    if state.legacy is not None or (state.favor is not None and state.favor.offered):
        raise DecisionRefused("Resolve the pending family decision first")
    before = world.model_dump_json()
    state.ambient = ambient.transition(world, state.ambient, mode, authoritative_now)
    if world.model_dump_json() != before:
        raise ValueError("Ambient state changed the annual world")
    state.revision = next_revision
    return {**_card(state), "ambient": ambient.recap(world, state.ambient)}


_WRITERS = {
    "ambient_transition": _ambient_transition,
    "answer_family_offer": _answer_family_offer,
    "choose_legacy": _choose_legacy,
    "continue_as_heir": _continue_as_heir,
    "new_life": _new_life,
    "play_one_year": _play_one_year,
    "play_planned_year": _play_planned_year,
    "relationship_interact": _relationship_interact,
    "shared_ambition_propose": _shared_ambition_propose,
    "shared_ambition_decide": _shared_ambition_decide,
    JOURNEY_ACTION: _relationship_journey_decide,
    AGENCY_ACTION: _npc_agency_enable,
    MOMENT_ACTION: _living_moment_decide,
    LIFE_ACTION: _life_action_decide,
    "resume_life": _resume_life,
    "start_life": _start_life,
}


def _validate(old, new, action, args, expected):
    w = new.world
    require(w is not None and (w.current_year, new.revision) == expected,
            "Candidate does not match authorized year and revision")
    person = w.protagonist()
    cutoff = person.death_year if person.death_year is not None else w.current_year
    require(0 <= cutoff - person.birth_year <= 200, "Invalid session age")
    validate_lives(new)
    if action == "relationship_interact":
        replay = old.world.model_copy(deep=True)
        event = relationships.interact(replay, args["target_id"], args["action"], args.get("evidence"))
        require(replay.model_dump() == w.model_dump() and new.story == event.description,
                "Relationship settlement differs from the offered action")
    if action in {"start_life", "new_life"}:
        from aetherweave.models.money import verify_snapshot, verify_transition
        verify_snapshot(w, canonical=True)
        verify_transition(None, w)
    if action == "start_life":
        require(not new.paused and w.seed == args["seed"], "Unexpected initial world")
    elif action in authority.SWITCH:
        # Independently reconstruct the archive, including the disabled clocks.
        previous = Life.model_validate(old.model_dump())
        if previous.ambient is not None:
            previous.ambient = previous.ambient.model_copy(update={"enabled": False})
        archive = dict(old.paused)
        archive[old.revision] = previous
        if action == "resume_life":
            target = archive.pop(args["slot"])
            if target.ambient is not None:
                target = target.model_copy(update={"ambient": target.ambient.model_copy(update={"enabled": False})})
            require(new.model_dump(exclude={"revision"}) == target.model_dump(exclude={"revision"}),
                    "Resumed life changed")
        else:
            require((args["seed"] is None or w.seed == args["seed"]) and new.ambient is None
                    and new.legacy is None and new.favor is None, "Unexpected new world")
        require(new.paused == archive, "Unexpected archive change")
    else:
        if action != "ambient_transition":
            from aetherweave.models.money import verify_transition
            if action not in GOAL_ACTIONS and action not in {JOURNEY_ACTION, AGENCY_ACTION, MOMENT_ACTION, LIFE_ACTION}:
                for char in w.characters.values():
                    char.finances.canonicalize()
                    char.career.canonicalize_wage()
            elif action in GOAL_ACTIONS:
                # Negotiation is a same-year agreement only. Even legacy
                # subcent balances must not be silently migrated here.
                require(w.model_dump(exclude={"shared_ambition", "event_log"}) ==
                        old.world.model_dump(exclude={"shared_ambition", "event_log"}),
                        "Goal negotiation changed unrelated state")
            verify_transition(old.world, w)
        authority.world(old.world, w, action, heir=args.get("heir_id"))
        from aetherweave.simulation.shared_ambitions import verify_goal_transition
        verify_goal_transition(old.world,w,action)
        from aetherweave.simulation.relationship_journey import verify_journey_transition
        verify_journey_transition(old.world,w,action)
        from aetherweave.simulation.npc_agency import verify_agency_transition
        verify_agency_transition(old.world,w,action)
        from aetherweave.simulation.living_moments import verify_transition as verify_moments
        verify_moments(old.world,w,action,args)
        from aetherweave.simulation.life_actions import verify_transition as verify_life_actions
        verify_life_actions(old.world,w,action,args)
        from aetherweave.simulation.lifecycle_contract import verify_lifecycle_transition
        verify_lifecycle_transition(old.world,w,action)
        require(new.paused == old.paused, "Ordinary turn changed paused lives")
        if action == "ambient_transition":
            require(new.model_dump(exclude={"revision", "ambient"}) ==
                    old.model_dump(exclude={"revision", "ambient"}), "Ambient changed the game")
        else:
            require(new.ambient == old.ambient, "Unexpected ambient mutation")
        if action == "continue_as_heir":
            require(new.legacy is not None and new.legacy.heir_id == w.protagonist_id
                    and new.favor is None, "Invalid legacy opening")
        if action == "choose_legacy":
            require(new.legacy is None and (new.favor is not None) == (args["choice_id"] == "share"),
                    "Invalid legacy closure")
        if action == "answer_family_offer":
            require(new.favor is None, "Offer not consumed")
        if action in {"relationship_interact", JOURNEY_ACTION, AGENCY_ACTION, MOMENT_ACTION, LIFE_ACTION} or action in GOAL_ACTIONS:
            require(new.legacy == old.legacy and new.favor == old.favor,
                    "Unexpected family state change")
        if action in authority.YEAR_ACTIONS:
            require(w.schema_version == 2, "Annual rules not selected")
    # Validate the actual serialized active model and archive, including in-place edits.
    active, paused = new.payloads()
    Session.model_validate_json(active)
    Paused.model_validate_json(paused)


def validate_lives(state):
    """Shared admission checks for active and paused worlds, including restores."""
    require(state.world is not None and 1 <= state.revision <= 1000, "Invalid active state")
    require(len(state.paused) <= MAX_PAUSED and all(
        1 <= key == life.revision < state.revision for key, life in state.paused.items()),
        "Invalid saved slot")
    seeds = set()
    for life in [state, *state.paused.values()]:
        w = life.world
        require(w is not None and w.seed not in seeds and w.protagonist_id in w.characters,
                "Invalid active or paused identity")
        seeds.add(w.seed)
        from aetherweave.models.money import verify_snapshot
        verify_snapshot(w, canonical=False)
        from aetherweave.simulation.shared_ambitions import validate_committed_world
        validate_committed_world(w)
        from aetherweave.simulation.relationship_journey import validate_committed_world as validate_journey
        validate_journey(w)
        from aetherweave.simulation.npc_agency import validate_committed_world as validate_agency
        validate_agency(w)
        from aetherweave.simulation.living_moments import validate_committed_world as validate_moments
        validate_moments(w)
        from aetherweave.simulation.life_actions import validate_committed_world as validate_actions
        validate_actions(w)
        actor = w.protagonist()
        require(actor.id == w.protagonist_id and actor.is_protagonist and
                all(k == p.id and p.is_protagonist == (k == actor.id) for k, p in w.characters.items()),
                "Ambiguous protagonist")
        require(life.ambient is None or life.ambient.seed == w.seed, "Invalid ambient owner")
        if life.legacy is not None:
            require(life.favor is None, "Invalid legacy state")
            validate_legacy(w, life.legacy)
        if life.favor is not None:
            f = life.favor
            require(f.heir_id == actor.id and f.sibling_id != actor.id and f.sibling_id in w.characters
                    and f.cause < len(w.event_log) and w.event_log[f.cause].origin == "rule:legacy_playtest"
                    and w.event_log[f.cause].involved[:2] == [actor.id, f.sibling_id],
                    "Invalid family offer provenance")


def execute(state, action, args):
    """Only called on a detached copy or inside an uncommitted SQLite transaction."""
    require(action in _WRITERS, "Unknown decision")
    if action == "start_life" and state.world is not None:
        return _card(state)
    if action != "start_life":
        _current(state, args["revision"])
        validate_lives(state)
        stage = _card(state)["stage"]
        if action not in authority.SWITCH:
            wanted = {"continue_as_heir": "ended", "choose_legacy": "legacy",
                      "answer_family_offer": "favor"}.get(action, "playing")
            require(stage == wanted, "Resolve the pending family decision or read the current stage first.")
    old = state.model_copy(deep=True)
    target = 0
    if action == "resume_life":
        require(args["slot"] in old.paused, "Choose a paused life from the current card.")
        target = old.paused[args["slot"]].world.current_year
    expected = authority.session(action, old.world.current_year if old.world else 0, old.revision, target)
    card = _WRITERS[action](state, expected[1], **args)
    _validate(old, state, action, args, expected)
    require(all(card.get(k) == v for k, v in _card(state).items()), "Card and final state disagree")
    if action in {"play_one_year", "play_planned_year"}:
        from aetherweave.simulation.annual_choices import participation_receipt
        plan = args["choice_id"] if action == "play_one_year" else args["plan_id"]
        require("movements_v1" in card["year_summary"]["finances"], "Missing annual movement evidence")
        contacts = participation_receipt(old.world, state.world, plan)
        if contacts:
            card["year_summary"]["participation"] = contacts
    state._permit = (old.payloads(), state.payloads())
    return card
