# Experimental, generated from existing AetherWeave game methods. No MCP transport.
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, Annotated, Any
from pydantic import Field
from aetherweave.models import ActionIntent, WorldState
from aetherweave.simulation.actions import CUSTOM_SENTINEL, derive_options
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation import living_relationships as relationships
from aetherweave.simulation import year_plan as planning
from aetherweave.simulation import conversational as conversation
from aetherweave.simulation import life_journal as journal
from aetherweave.simulation import ambient_life as ambient
from continuity import MAX_PAUSED, Life, Session, SessionStore, advance_favor, offer_card, resolve_favor, schedule_favor
from decisions import execute, _card, _current, GoalCents, GoalYear, GoalDigest, shared_ambition_status_for, shared_ambition_preview_for, relationship_journey_status_for, relationship_journey_preview_for, npc_agency_status_for, living_moment_status_for, living_moment_preview_for, life_action_catalog_for, life_action_preview_for, travel_preferences_for
from aetherweave.simulation.living_moments import Activity, Mode
from aetherweave.simulation.life_actions import Kind
Revision = Annotated[int, Field(strict=True, ge=1, le=1000)]
Seed = Annotated[int, Field(strict=True, ge=0, le=999_999)]
current = ContextVar('aetherweave_request_state')
@contextmanager
def _session(*, write=False):
    state = current.get()
    staged = state.model_copy(deep=True) if write else state
    yield staged
    if write:
        staged.consume(state.payloads())
        current.set(staged)


def show_life_card() -> dict[str, Any]:
    """Open AetherWeave's current turn card without advancing the simulation."""
    with _session() as state:
        return _card(state)


def start_life(seed: Seed = 42) -> dict[str, Any]:
    """Start one fictional life, or return the existing life without resetting it."""
    with _session(write=True) as state:
        return execute(state, "start_life", dict(seed=seed))


def new_life(revision: Revision, seed: Seed | None = None) -> dict[str, Any]:
    """Only on explicit request for a new life, pause this life and start another."""
    with _session(write=True) as state:
        return execute(state, "new_life", dict(revision=revision, seed=seed))


def resume_life(revision: Revision, slot: Revision) -> dict[str, Any]:
    """On explicit request, swap the active life with a paused slot from the current card."""
    with _session(write=True) as state:
        return execute(state, "resume_life", dict(revision=revision, slot=slot))


def play_one_year(revision: Revision, choice_id: str) -> dict[str, Any]:
    """On explicit request, advance exactly one fictional year using a listed choice or 'drift'."""
    with _session(write=True) as state:
        return execute(state, "play_one_year", dict(revision=revision, choice_id=choice_id))


def continue_as_heir(revision: Revision, heir_id: str) -> dict[str, Any]:
    """After death, continue as a living child and open the inheritance scene."""
    with _session(write=True) as state:
        return execute(state, "continue_as_heir", dict(revision=revision, heir_id=heir_id))


def choose_legacy(revision: Revision, choice_id: str) -> dict[str, Any]:
    """Resolve the fictional inheritance once, without advancing time."""
    with _session(write=True) as state:
        return execute(state, "choose_legacy", dict(revision=revision, choice_id=choice_id))


def answer_family_offer(revision: Revision, choice_id: str) -> dict[str, Any]:
    """Accept or decline the fictional sibling offer only on the player's explicit choice."""
    with _session(write=True) as state:
        return execute(state, "answer_family_offer", dict(revision=revision, choice_id=choice_id))

def relationship_contacts() -> dict[str, Any]:
    """List fictional contacts without changing the current life."""
    with _session() as state:
        if state.world is None:
            return {"revision": 0, "contacts": []}
        return {"revision": state.revision, "contacts": relationships.contacts(state.world)}


def relationship_scene(target_id: str, topic: str = "") -> dict[str, Any]:
    """Read an evidence-grounded fictional conversation, no time or save change."""
    with _session() as state:
        if state.world is None:
            raise ValueError("Start a fictional life first.")
        result = relationships.scene(state.world, target_id, topic)
        result["revision"] = state.revision
        if state.revision >= 1000 or state.legacy is not None or (state.favor is not None and state.favor.offered):
            result["choices"] = []
            result["invitation_blocker"] = result["shared_goal_participant_blocker"] = "No new decision is available at this saved revision."
            result["outing_options"] = {"modes": [], "activities": []}
            for field in ("proposal_blocker", "social_blocker", "date_blocker"):
                result[field] = result["invitation_blocker"]
        return result


def relationship_interact(revision: Revision, target_id: str, action: str,
                            evidence: int | None = None) -> dict[str, Any]:
    """Only on explicit player choice, commit one offered relationship action. No year advances."""
    with _session(write=True) as state:
        return execute(state, "relationship_interact", dict(revision=revision, target_id=target_id, action=action, evidence=evidence))

def family_tree() -> dict[str, Any]:
    """Read the fictional recorded family tree without advancing the life."""
    with _session() as state:
        if state.world is None:
            return {"revision":0,"nodes":[],"edges":[]}
        return {"revision":state.revision,**relationships.family_snapshot(state.world)}


def world_updates(after: int = -1) -> dict[str, Any]:
    """Read meaningful committed events for an opt-in recap; never advances game time."""
    with _session() as state:
        if state.world is None:
            return {"revision":0,"cursor":-1,"events":[],"has_more":False}
        return {"revision":state.revision,**relationships.world_updates(state.world,after)}


def year_plan() -> dict[str, Any]:
    """Offer grounded, context-specific fictional year plans without changing the save.
    Present their tradeoffs; never promise an outcome or advance time from a read.
    """
    with _session() as state:
        if state.world is None:
            return {"stage": "start", "revision": 0, "choices": []}
        result = planning.describe(state.world)
        result["revision"] = state.revision
        if state.legacy is not None or (state.favor is not None and state.favor.offered) or state.revision >= 1000:
            result["choices"] = []
            result["guide"]["recommended_choice_ids"] = []
            result["guide"]["note"] = "Resolve the existing committed-life decision or capacity limit before selecting another year."
            result["guide"]["all_choices_available"] = False
        return result


def play_planned_year(revision: Revision, plan_id: Annotated[str, Field(max_length=80)]) -> dict[str, Any]:
    """On explicit player choice, execute one offered year plan, advancing exactly one fictional year.
    Require the exact plan ID and revision returned by year_plan; no free-text mutation.
    """
    with _session(write=True) as state:
        return execute(state, "play_planned_year", dict(revision=revision, plan_id=plan_id))

def _conversation_blocked(state: Session) -> bool:
    return state.revision >= 1000 or state.legacy is not None or (state.favor is not None and state.favor.offered)

def voice_plan(plan_id: Annotated[str, Field(max_length=80)] = "", target_id: Annotated[str, Field(max_length=200)] = "", focus: Literal["", "career", "finances", "health", "relationships", "education", "skills", "family"] = "",
               objective: Literal["", "home_savings", "career", "wellbeing", "education", "skills", "family", "relationship", "dating", "shared_home"] = "",
               constraint: Literal["", "protect_stress", "protect_savings"] = "",
               contact_name: Annotated[str, Field(max_length=160)] = "") -> dict[str, Any]:
    """Read contextual plans or compare a player's natural-language goal by mapping to objective and constraint. For saving for a home without worsening stress use home_savings/protect_stress. Resolve named contacts explicitly, never guess. Discuss measured tradeoffs; no prediction or commit. Use year_plan for all offers; commit only an explicit exact plan and revision."""
    with _session() as state:
        if state.world is None:
            return {"stage":"start","revision":0,"choices":[]}
        return conversation.voice_plan(state.world,state.revision,plan_id,target_id,blocked=_conversation_blocked(state), focus=focus, objective=objective, constraint=constraint, contact_name=contact_name)


def inspect_contact(target_id: Annotated[str, Field(min_length=1,max_length=200)], topic: Annotated[str, Field(max_length=200)] = "", memory_year: Annotated[int, Field(strict=True,ge=1800,le=5000)] | None = None) -> dict[str, Any]:
    """Inspect recorded fictional relationship history, beliefs and commitments. Use exact contact ID; a memory query never changes the world."""
    with _session() as state:
        if state.world is None:
            raise ValueError("Start a fictional life first.")
        return conversation.contact_brief(state.world,state.revision,target_id,topic,memory_year,blocked=_conversation_blocked(state))


def life_recap(opt_in: Annotated[bool, Field(strict=True)] = False, cursor: Annotated[str, Field(max_length=100)] | None = None) -> dict[str, Any]:
    """Read committed fictional updates only after player opts in; never schedule, advance time, or invent events. Keep the returned cursor for the same life."""
    with _session() as state:
        if state.world is None:
            return {"stage":"start","revision":0,"events":[]}
        return journal.life_recap(state.world,state.revision,cursor,opt_in)


def life_journal(cursor: Annotated[str, Field(max_length=100)] | None = None, limit: Annotated[int, Field(strict=True,ge=1,le=12)] = 12) -> dict[str, Any]:
    """Read a bounded portable journal page of recorded fictional events, with evidence and continuity across generations. Never advances time or exports private account data."""
    with _session() as state:
        if state.world is None:
            return {"stage":"start","revision":0,"events":[]}
        return journal.life_journal(state.world,state.revision,cursor,limit)



def ambient_status(after: int = 0) -> dict[str, Any]:
    """Read committed ambient moments only, with no clock or save mutation."""
    with _session() as state:
        if state.world is None:
            return {"revision": 0, "enabled": False, "cursor": 0, "moments": []}
        return {"revision": state.revision, **ambient.recap(state.world, state.ambient, after)}


def ambient_transition(revision: Revision, mode: ambient.Mode, authoritative_now: int) -> dict[str, Any]:
    """Internal host-clock operation; never pass a client-supplied clock."""
    with _session(write=True) as state:
        return execute(state, "ambient_transition", dict(revision=revision, mode=mode, authoritative_now=authoritative_now))


def shared_ambition_status() -> dict[str, Any]:
    """Read the current fictional shared goal; no time or save change."""
    with _session() as state:
        return shared_ambition_status_for(state)


def preview_shared_ambition(target_id: Annotated[str,Field(min_length=1,max_length=128)], protagonist_target_cents: GoalCents,
                            participant_target_cents: GoalCents, protagonist_reserve_cents: GoalCents,
                            participant_reserve_cents: GoalCents, review_year: GoalYear, deadline_year: GoalYear, guardrail: Literal["", "protect_stress", "protect_savings"] | None = None) -> dict[str, Any]:
    """Preview fictional terms and independent NPC response; no commitment. Guardrail is player-owned: omit to keep existing, empty to remove; present it before confirmation."""
    with _session() as state:
        return shared_ambition_preview_for(state,target_id,protagonist_target_cents=protagonist_target_cents,
            participant_target_cents=participant_target_cents,protagonist_reserve_cents=protagonist_reserve_cents,
            participant_reserve_cents=participant_reserve_cents,review_year=review_year,deadline_year=deadline_year,guardrail=guardrail)


def shared_ambition_propose(revision: Revision, target_id: Annotated[str,Field(min_length=1,max_length=128)],
                            protagonist_target_cents: GoalCents,participant_target_cents: GoalCents,
                            protagonist_reserve_cents: GoalCents,participant_reserve_cents: GoalCents,
                            review_year: GoalYear,deadline_year: GoalYear,offer_digest: GoalDigest, guardrail: Literal["", "protect_stress", "protect_savings"] | None = None) -> dict[str, Any]:
    """Commit the explicitly chosen, exact previewed proposal, including guardrail (explicit empty if preview has none). No year or funds move."""
    with _session(write=True) as state:
        return execute(state,"shared_ambition_propose",dict(revision=revision,target_id=target_id,
            protagonist_target_cents=protagonist_target_cents,participant_target_cents=participant_target_cents,
            protagonist_reserve_cents=protagonist_reserve_cents,participant_reserve_cents=participant_reserve_cents,
            review_year=review_year,deadline_year=deadline_year,offer_digest=offer_digest,guardrail=guardrail))


def shared_ambition_decide(revision: Revision, decision: str, terms_digest: GoalDigest) -> dict[str, Any]:
    """Confirm the exact counteroffer or withdraw; no year or funds move."""
    with _session(write=True) as state:
        return execute(state,"shared_ambition_decide",dict(revision=revision,decision=decision,terms_digest=terms_digest))

def relationship_journey_status() -> dict[str, Any]:
    """Read the fictional relationship journey and available steps; never advance time."""
    with _session() as state:
        return relationship_journey_status_for(state)


def preview_relationship_journey(target_id: Annotated[str,Field(min_length=1,max_length=128)], step: Literal["invite_date","commit_relationship","withdraw"]) -> dict[str, Any]:
    """Preview an exact fictional invitation or withdrawal (divorce if married) and independent NPC response. Never assume consent."""
    with _session() as state:
        return relationship_journey_preview_for(state,target_id,step)


def relationship_journey_decide(revision: Revision, target_id: Annotated[str,Field(min_length=1,max_length=128)],
                                 step: Literal["invite_date","commit_relationship","withdraw"], offer_digest: GoalDigest) -> dict[str, Any]:
    """Commit only the displayed exact choice after explicit player confirmation. No year or money moves."""
    with _session(write=True) as state:
        return execute(state,"relationship_journey_decide",dict(revision=revision,target_id=target_id,step=step,offer_digest=offer_digest))


def recorded_event_evidence(revision: Revision,
    protagonist_id: Annotated[str,Field(min_length=1,max_length=200)],
    event_index: Annotated[int,Field(strict=True,ge=0,le=20000)],
    event_year: Annotated[int,Field(strict=True,ge=1800,le=5000)],
    expected_title: Annotated[str,Field(min_length=1,max_length=120)] | None = None,
    actor_id: Annotated[str,Field(min_length=1,max_length=200)] | None = None,
    participant_id: Annotated[str,Field(min_length=1,max_length=200)] | None = None) -> dict[str,Any]:
    """Read exact recorded event fields with current life identity and revision. Not a narration verifier. Do not infer agency from participation."""
    with _session() as state:
        if state.world is None:
            raise ValueError("Start a fictional life first.")
        return journal.recorded_event_evidence(state.world,state.revision,revision,protagonist_id,event_index,event_year,expected_title,actor_id,participant_id)

def npc_agency_status(target_id: Annotated[str,Field(min_length=1,max_length=128)] | None = None) -> dict[str,Any]:
    """Read bounded independent NPC goals, actual initiative history, or eligibility to enable. No time advances."""
    with _session() as state:
        return npc_agency_status_for(state,target_id)


def npc_agency_enable(revision: Revision) -> dict[str,Any]:
    """Only after explicit confirmation, activate independent NPC goals. They choose their own preferences; no year or money moves."""
    with _session(write=True) as state:
        return execute(state,"npc_agency_enable",dict(revision=revision))



def chronicle_summary(view: Literal["life", "family", "threads", "finances"] = "life") -> dict[str, Any]:
    with _session() as state:
        return journal.chronicle(state.world, state.revision, view)

def living_moment_status() -> dict[str, Any]:
    """Read the fictional outing catalog, remaining yearly proposals, and recent recorded moments."""
    with _session() as state:
        return living_moment_status_for(state)


def preview_living_moment(target_id: Annotated[str,Field(min_length=1,max_length=128)],
    activities: Annotated[list[Activity],Field(min_length=1,max_length=3)], mode: Mode,
    budget_cents: Annotated[int,Field(strict=True,ge=0,le=100000)]) -> dict[str,Any]:
    """Preview an exact within-year fictional outing (e.g. gym, healthy_dinner, movie). Resolve contact ID first. Show agenda, total fictional cost, duration and independent response before asking to confirm. No state change."""
    with _session() as state:
        return living_moment_preview_for(state,target_id,activities,mode,budget_cents)


def living_moment_decide(revision:Revision,target_id:Annotated[str,Field(min_length=1,max_length=128)],
    activities:Annotated[list[Activity],Field(min_length=1,max_length=3)],mode:Mode,
    budget_cents:Annotated[int,Field(strict=True,ge=0,le=100000)],offer_digest:GoalDigest) -> dict[str,Any]:
    """Only after explicit confirmation commit the exact previewed outing and NPC response. Accepted outings have measured fictional costs/effects; decline or alternative costs nothing. No year advances. Never invent an outing."""
    with _session(write=True) as state:
        return execute(state,"living_moment_decide",dict(revision=revision,target_id=target_id,activities=activities,mode=mode,budget_cents=budget_cents,offer_digest=offer_digest))


def life_action_catalog() -> dict[str, Any]:
    """Discover canonical intent mechanics, exact parameters and real alternatives. Read only; never invent actions."""
    with _session() as state:
        return life_action_catalog_for(state)


def travel_preferences(target_id: Annotated[str,Field(min_length=1,max_length=128)], scope: Literal["local","domestic","international"]) -> dict[str, Any]:
    """Read a contact's model-derived fictional destination and activity preferences, not consent or invented memories."""
    with _session() as state:
        return travel_preferences_for(state,target_id,scope)


def preview_life_action(kind: Kind, parameters: dict[str, Any]) -> dict[str, Any]:
    """Preview structured everyday plans (including housing, care, courses, wedding, invoices), shared journeys or proposals using exactly the parameters from life_action_catalog. No write."""
    with _session() as state:
        return life_action_preview_for(state,kind,parameters)


def life_action_decide(revision: Revision,kind:Kind,parameters:dict[str,Any],offer_digest:GoalDigest) -> dict[str, Any]:
    """Only after explicit player confirmation commit the exact preview. Never invent acceptance, spend real money or advance a year."""
    with _session(write=True) as state:
        return execute(state,"life_action_decide",dict(revision=revision,kind=kind,parameters=parameters,offer_digest=offer_digest))


