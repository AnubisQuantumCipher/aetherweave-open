"""Single-player AetherWeave alpha. Private stdio only; no regular saves."""

from contextlib import contextmanager
import os
from pathlib import Path
from threading import RLock
from typing import Literal, Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from aetherweave.models import ActionIntent, WorldState
from aetherweave.simulation.actions import CUSTOM_SENTINEL, derive_options
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.simulation import living_relationships as relationships
from aetherweave.simulation import year_plan as planning
from aetherweave.simulation import conversational as conversation
from aetherweave.simulation import life_journal as journal

from continuity import MAX_PAUSED, Life, Session, SessionStore, advance_favor, offer_card, resolve_favor, schedule_favor
from decisions import contact_read, execute as _execute, _card, _current, GoalCents, GoalYear, GoalDigest, shared_ambition_status_for, shared_ambition_preview_for, relationship_journey_status_for, relationship_journey_preview_for, npc_agency_status_for, living_moment_status_for, living_moment_preview_for, life_action_catalog_for, life_action_preview_for, travel_preferences_for
from aetherweave.simulation.living_moments import Activity, Mode
from aetherweave.simulation.life_actions import Kind

URI = "ui://aetherweave/turn.html"
CHRONICLE_URI = "ui://aetherweave/chronicle.html"
_ALPHA_READ_TOOLS = frozenset({
    "show_life_card", "open_dashboard", "chronicle_summary", "render_chronicle", "recap_life", "read_life_history", "relationship_contacts",
    "relationship_scene", "family_tree", "world_updates", "year_plan",
    "voice_plan", "inspect_contact", "life_recap", "life_journal",
    "shared_ambition_status", "preview_shared_ambition", "relationship_journey_status",
    "preview_relationship_journey", "npc_agency_status", "recorded_event_evidence", "living_moment_status", "preview_living_moment", "life_action_catalog", "preview_life_action", "travel_preferences",
})


class AlphaMCP(FastMCP):
    """Explicit read-only option for the trusted local transport."""
    async def list_tools(self):
        tools = await super().list_tools()
        if os.environ.get("AETHERWEAVE_MCP_READ_ONLY") not in (None, "0"):
            return [t for t in tools if t.name in _ALPHA_READ_TOOLS]
        return tools

    async def call_tool(self, name, arguments):
        if os.environ.get("AETHERWEAVE_MCP_READ_ONLY") not in (None, "0") and name not in _ALPHA_READ_TOOLS:
            raise ValueError("Local MCP read-only mode; no game operation applied.")
        # FastMCP can otherwise silently discard extra keyword arguments.
        # The player must never commit an action differing from their terms.
        definitions = {t.name: t for t in await super().list_tools()}
        tool = definitions.get(name)
        if tool is None:
            raise ValueError("This action is not supported here. Nothing was committed. "
                             "Read life_action_catalog for activities or year_plan for yearly plans. "
                             "Never substitute another action.")
        allowed = set(tool.inputSchema.get("properties", {}))
        if type(arguments) is not dict or set(arguments) - allowed:
            raise ValueError("Unexpected action arguments; nothing committed.")
        return await super().call_tool(name, arguments)


app = AlphaMCP("AetherWeave Playtest")
_lock = RLock()
_memory = Session()
_store: SessionStore | None = None
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
COMMIT_WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
Revision = Annotated[int, Field(strict=True, ge=1, le=1000)]
Seed = Annotated[int, Field(strict=True, ge=0, le=999_999)]


@contextmanager
def _session(*, write: bool = False):
    global _memory, _store
    if write and os.environ.get("AETHERWEAVE_MCP_READ_ONLY") not in (None,"0"):
        raise ValueError("Local MCP read-only mode; no game operation applied.")
    with _lock:
        path = os.environ.get("AETHERWEAVE_ALPHA_DB")
        if path:
            if _store is None:
                _store = SessionStore(path)
            with _store.session(write=write) as state:
                yield state
        else:
            state = _memory.model_copy(deep=True) if write else _memory
            yield state
            if write:
                state.consume(_memory.payloads())
                _memory = state




_LOCAL_REVIEW = (
    "Read-only local chat. Compare options here. Changes require an authorized writable client "
    "for this same local save. Check the life and revision there before confirming an exact choice. "
    "A hosted Site can have a separate save."
)


def _review_read(view: dict[str, Any]) -> dict[str, Any]:
    if os.environ.get("AETHERWEAVE_MCP_READ_ONLY") in (None, "0"):
        return view
    out = {**view, "mcp_write_policy": "private_read_only", "review_instruction": _LOCAL_REVIEW}
    if "commit_instruction" in view:
        out["commit_instruction"] = _LOCAL_REVIEW
    if "existing_routes" in view:
        out["existing_routes"] = [{"intent": route["intent"], "preview": route["preview"]}
                                  for route in view["existing_routes"]]
        out["instruction"] = _LOCAL_REVIEW + " Explain missing mechanics and never substitute an action."
    return out


def _conversation_card(card: dict[str, Any]) -> dict[str, Any]:
    # Only render reserved annual headline markers. They never establish event identity.
    if os.environ.get("AETHERWEAVE_MCP_LEGACY_CARD") != "1":
        story = card.get("story", "")
        if story.startswith("Year "):
            story = story.replace("Milestone: ", "Aspiration label (check personal evidence): ")
            card = {**card, "story": story.replace("Achieved: ", "Aspiration award (check personal evidence): ")}
        for row in card.get("year_summary", {}).get("events", []):
            if row.get("origin") == "agent:aspirations":
                row["aspiration_notice"] = relationships.ASPIRATION_NOTE
    # The stored card and compatibility action authority remain unchanged.
    # Ordinary conversational clients must not mistake legacy options for all plans.
    if card.get("stage") != "playing" or os.environ.get("AETHERWEAVE_MCP_LEGACY_CARD") == "1":
        # Only the explicitly configured trusted local compatibility runner
        # needs the historical canonical card; no MCP argument switches this.
        return card
    if card.get("revision", 0) >= 1000:
        return {**card, "choices": [], "next_year": {"mode": "blocked", "instruction": "Resolve the capacity limit first."}}
    if os.environ.get("AETHERWEAVE_MCP_READ_ONLY") not in (None, "0"):
        return {**card, "choices": [], "next_year": {
            "mode": "contextual", "shortlist_tool": "voice_plan", "all_plans_tool": "year_plan",
            "instruction": "Read voice_plan or year_plan for offers and life_action_catalog for activities today. "
                           + _LOCAL_REVIEW,
        }}
    return {**card, "choices": [], "next_year": {
        "mode": "contextual", "shortlist_tool": "voice_plan",
        "all_plans_tool": "year_plan", "commit_tool": "play_planned_year",
        "instruction": "Do not offer the classic categories as the next-year menu. "
        "Call voice_plan for contextual suggestions (goal objective and constraint, or focus/contact), "
        "year_plan for all actual offers. For a specific action instead of an entire year, call life_action_catalog first; never advance a year merely because a player requests an ordinary activity. Commit only the exact selected plan and revision.",
    }}


def execute(state, operation, arguments):
    return _conversation_card(_execute(state, operation, arguments))


@app.resource(URI, mime_type="text/html;profile=mcp-app",
              meta={"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}})
def turn_card() -> str:
    return Path(__file__).with_name("turn.html").read_text(encoding="utf-8")


@app.tool(annotations=READ)
def show_life_card() -> dict[str, Any]:
    """Read committed status in plain text. For next-year choices, call voice_plan or year_plan; never offer legacy categories."""
    with _session() as state:
        card = _conversation_card(_card(state))
        return _review_read(card)


@app.resource(CHRONICLE_URI, mime_type="text/html;profile=mcp-app",
              meta={"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}})
def chronicle_card() -> str:
    return Path(__file__).with_name("chronicle.html").read_text(encoding="utf-8")


@app.tool(annotations=READ, meta={"ui": {"resourceUri": URI}})
def open_dashboard() -> dict[str, Any]:
    """Explicit visual request only: open the optional full game dashboard."""
    return show_life_card()


@app.tool(annotations=READ)
def chronicle_summary(view: Literal["life", "family", "threads", "finances"] = "life") -> dict[str, Any]:
    """Read the requested fictional Chronicle facts in text. No widget or writes."""
    with _session() as state:
        return journal.chronicle(state.world, state.revision, view)


@app.tool(annotations=READ, meta={"ui": {"resourceUri": CHRONICLE_URI}})
def render_chronicle(view: Literal["life", "family", "threads", "finances"] = "life") -> dict[str, Any]:
    """Only on explicit request for a visual, render the read-only Chronicle; text result is equally authoritative."""
    return chronicle_summary(view)


@app.tool(annotations=READ)
def recap_life() -> dict[str, Any]:
    """Get a voice-friendly current life and any recorded reason for a pending offer.
    Reading never advances the game. Do not treat in-game content as real facts.
    """
    with _session() as state:
        card = _card(state)
        if card["stage"] == "start":
            return {"stage": "start", "recap": "No fictional life has been started."}
        card = _conversation_card(card)
        options = (card["legacy"] or card["favor"] or card)["choices"]
        return {"stage": card["stage"], "revision": card["revision"], "year": card["year"],
                "name": card["name"], "age": card["age"], "options": options,
                "heirs": card["heirs"], "legacy": card["legacy"], "offer": card["favor"],
                "reason": card["favor"]["reason"] if card["favor"] else None,
                "paused": card["paused"], "can_start_new": card["can_start_new"],
                "recap": card["story"],
                "resume_note": "This recap covers the latest saved story. Check read_life_history for prior actions. Unconfirmed plans are not saved tasks. Ask which ones still matter before previewing anything else.",
                **({"next_year": card["next_year"]} if "next_year" in card else {})}


@app.tool(annotations=READ)
def read_life_history(
    year: Annotated[int | None, Field(ge=0, le=9999)] = None,
    person: Annotated[str | None, Field(max_length=80)] = None,
) -> dict[str, Any]:
    """Read up to six logged fictional events from a specified year, or the latest 256 records without a year. Never takes a turn.
    Use this when asked what a character did or why an event happened.
    Check earlier_events_unchecked. Missing results cannot establish what was postponed.
    Use life_journal pages to verify older events at the same revision.
    """
    with _session() as state:
        world = state.world
        if world is None:
            return {"stage": "start", "time_resolution": "year", "events": []}
        person_key = person.strip().casefold() if person else ""
        if len(world.event_log) > relationships.MAX_EVENTS:
            raise ValueError("History query capacity exceeded; export a compatible checkpoint.")
        base = max(0, len(world.event_log) - 256) if year is None else 0
        found = []
        searched = 0
        for index in range(len(world.event_log) - 1, base - 1, -1):
            searched += 1
            event = world.event_log[index]
            if year is not None and year != event.year:
                continue
            actor = event.actor_id if event.actor_id in world.characters else None
            participants = list(dict.fromkeys(c for c in event.involved if c in world.characters))
            if person_key and (
                person_key not in event.description.casefold()
                and not any(person_key in world.characters[c].name.casefold()
                            for c in [*participants, actor] if c is not None)
            ):
                continue
            cause = world.event_log[event.cause_id] if (
                event.cause_id is not None and 0 <= event.cause_id < index
            ) else None
            found.append({
                **relationships.aspiration_review(world, index),
                "event_index": index, "year": event.year, "title": event.title,
                "description": event.description, "origin": event.origin,
                "actor_id": actor, "recorded_participant_ids": participants,
                "cause": {"event_index": event.cause_id, "year": cause.year,
                          "title": cause.title} if cause else None,
            })
            if len(found) == 6:
                break
        return {"time_resolution": "year", "year": world.current_year,
                "revision": state.revision, "events": found,
                "searched_recent_events": searched,
                "earlier_events_unchecked": searched < len(world.event_log),
                "history_note": "Newest matches only. Earlier records may be unchecked. Use life_journal pages at this revision for a fuller review. Do not infer unfinished plans from missing events."}


@app.tool(annotations=WRITE)
def start_life(seed: Seed = 42) -> dict[str, Any]:
    """Start one fictional life, or return the existing life without resetting it."""
    with _session(write=True) as state:
        return execute(state, "start_life", dict(seed=seed))


@app.tool(annotations=WRITE)
def new_life(revision: Revision, seed: Seed | None = None) -> dict[str, Any]:
    """Only on explicit request for a new life, pause this life and start another."""
    with _session(write=True) as state:
        return execute(state, "new_life", dict(revision=revision, seed=seed))


@app.tool(annotations=WRITE)
def resume_life(revision: Revision, slot: Revision) -> dict[str, Any]:
    """On explicit request, swap the active life with a paused slot from the current card."""
    with _session(write=True) as state:
        return execute(state, "resume_life", dict(revision=revision, slot=slot))


@app.tool(annotations=COMMIT_WRITE)
def play_one_year(revision: Revision, choice_id: str) -> dict[str, Any]:
    """Legacy compatibility only: do not select from this tool for ordinary play. Use voice_plan/year_plan then play_planned_year. An expressly requested classic choice or drift retains its historical behavior."""
    with _session(write=True) as state:
        return execute(state, "play_one_year", dict(revision=revision, choice_id=choice_id))


@app.tool(annotations=COMMIT_WRITE)
def continue_as_heir(revision: Revision, heir_id: str) -> dict[str, Any]:
    """After death, continue as a living child and open the inheritance scene."""
    with _session(write=True) as state:
        return execute(state, "continue_as_heir", dict(revision=revision, heir_id=heir_id))


@app.tool(annotations=COMMIT_WRITE)
def choose_legacy(revision: Revision, choice_id: str) -> dict[str, Any]:
    """Resolve the fictional inheritance once, without advancing time."""
    with _session(write=True) as state:
        return execute(state, "choose_legacy", dict(revision=revision, choice_id=choice_id))


@app.tool(annotations=COMMIT_WRITE)
def answer_family_offer(revision: Revision, choice_id: str) -> dict[str, Any]:
    """Accept or decline the fictional sibling offer only on the player's explicit choice."""
    with _session(write=True) as state:
        return execute(state, "answer_family_offer", dict(revision=revision, choice_id=choice_id))



@app.tool(annotations=READ)
def relationship_contacts() -> dict[str, Any]:
    """Up to 12 ranked contacts. To find others use voice_plan with objective relationship and contact_name (first or full name) or exact target_id. If ambiguous ask for clarification. Read relationship_scene for the selected contact. No state change."""
    with _session() as state:
        if state.world is None:
            return {"revision": 0, "contacts": []}
        return {"revision": state.revision, "contacts": relationships.contacts(state.world)}


@app.tool(annotations=READ)
def relationship_scene(target_id: str, topic: str = "") -> dict[str, Any]:
    """Read an evidence-grounded fictional conversation, no time or save change."""
    with _session() as state:
        if state.world is None:
            raise ValueError("Start a fictional life first.")
        return contact_read(state, target_id, topic)


@app.tool(annotations=COMMIT_WRITE)
def relationship_interact(revision: Revision, target_id: str, action: str,
                            evidence: int | None = None) -> dict[str, Any]:
    """Only on explicit player choice, commit one offered relationship action. No year advances."""
    with _session(write=True) as state:
        return execute(state, "relationship_interact", dict(revision=revision, target_id=target_id, action=action, evidence=evidence))



@app.tool(annotations=READ)
def family_tree() -> dict[str, Any]:
    """Read the fictional recorded family tree without advancing the life."""
    with _session() as state:
        if state.world is None:
            return {"revision":0,"nodes":[],"edges":[]}
        return {"revision":state.revision,**relationships.family_snapshot(state.world)}


@app.tool(annotations=READ)
def world_updates(after: int = -1) -> dict[str, Any]:
    """Read meaningful committed events for an opt-in recap; never advances game time."""
    with _session() as state:
        if state.world is None:
            return {"revision":0,"cursor":-1,"events":[],"has_more":False}
        return {"revision":state.revision,**relationships.world_updates(state.world,after)}




@app.tool(annotations=READ)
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


@app.tool(annotations=COMMIT_WRITE)
def play_planned_year(revision: Revision, plan_id: Annotated[str, Field(max_length=80)]) -> dict[str, Any]:
    """On explicit player choice, execute one offered year plan, advancing exactly one fictional year.
    Require the exact plan ID and revision returned by year_plan; no free-text mutation.
    """
    with _session(write=True) as state:
        return execute(state, "play_planned_year", dict(revision=revision, plan_id=plan_id))



def _conversation_blocked(state: Session) -> bool:
    return state.revision >= 1000 or state.legacy is not None or (state.favor is not None and state.favor.offered)

@app.tool(annotations=READ)
def voice_plan(plan_id: Annotated[str, Field(max_length=80)] = "", target_id: Annotated[str, Field(max_length=200)] = "", focus: Literal["", "career", "finances", "health", "relationships", "education", "skills", "family"] = "",
               objective: Literal["", "home_savings", "career", "wellbeing", "education", "skills", "family", "relationship", "dating", "shared_home"] = "",
               constraint: Literal["", "protect_stress", "protect_savings"] = "",
               contact_name: Annotated[str, Field(max_length=160)] = "") -> dict[str, Any]:
    """Read contextual plans or compare a player's natural-language goal by mapping to objective and constraint. For saving for a home without worsening stress use home_savings/protect_stress. Resolve named contacts explicitly, never guess. Discuss measured tradeoffs; no prediction or commit. Use year_plan for all offers; commit only an explicit exact plan and revision."""
    with _session() as state:
        if state.world is None:
            return {"stage":"start","revision":0,"choices":[]}
        return _review_read(conversation.voice_plan(state.world,state.revision,plan_id,target_id,blocked=_conversation_blocked(state),focus=focus, objective=objective, constraint=constraint, contact_name=contact_name))


@app.tool(annotations=READ)
def inspect_contact(target_id: Annotated[str, Field(min_length=1,max_length=200)], topic: Annotated[str, Field(max_length=200)] = "", memory_year: Annotated[int, Field(strict=True,ge=1800,le=5000)] | None = None) -> dict[str, Any]:
    """Inspect recorded fictional relationship history, beliefs and commitments. Use exact contact ID; a memory query never changes the world."""
    with _session() as state:
        if state.world is None:
            raise ValueError("Start a fictional life first.")
        return _review_read(contact_read(state, target_id, topic, brief=True, memory_year=memory_year))


@app.tool(annotations=READ)
def life_recap(opt_in: Annotated[bool, Field(strict=True)] = False, cursor: Annotated[str, Field(max_length=100)] | None = None) -> dict[str, Any]:
    """Read committed fictional updates only after player opts in; never schedule, advance time, or invent events. Keep the returned cursor for the same life."""
    with _session() as state:
        if state.world is None:
            return {"stage":"start","revision":0,"events":[]}
        return journal.life_recap(state.world,state.revision,cursor,opt_in)


@app.tool(annotations=READ)
def life_journal(cursor: Annotated[str, Field(max_length=100)] | None = None, limit: Annotated[int, Field(strict=True,ge=1,le=12)] = 12) -> dict[str, Any]:
    """Read a bounded portable journal page of recorded fictional events, with evidence and continuity across generations. Never advances time or exports private account data."""
    with _session() as state:
        if state.world is None:
            return {"stage":"start","revision":0,"events":[]}
        return journal.life_journal(state.world,state.revision,cursor,limit)




@app.tool(annotations=READ)
def shared_ambition_status() -> dict[str, Any]:
    """Read the current fictional shared goal; no time or save change."""
    with _session() as state:
        return shared_ambition_status_for(state)


@app.tool(annotations=READ)
def preview_shared_ambition(target_id: Annotated[str,Field(min_length=1,max_length=128)], protagonist_target_cents: GoalCents,
                            participant_target_cents: GoalCents, protagonist_reserve_cents: GoalCents,
                            participant_reserve_cents: GoalCents, review_year: GoalYear, deadline_year: GoalYear, guardrail: Literal["", "protect_stress", "protect_savings"] | None = None) -> dict[str, Any]:
    """Preview fictional terms and independent NPC response; no commitment. Guardrail is player-owned: omit to keep existing, empty to remove; present it before confirmation."""
    with _session() as state:
        return shared_ambition_preview_for(state,target_id,protagonist_target_cents=protagonist_target_cents,
            participant_target_cents=participant_target_cents,protagonist_reserve_cents=protagonist_reserve_cents,
            participant_reserve_cents=participant_reserve_cents,review_year=review_year,deadline_year=deadline_year,guardrail=guardrail)


@app.tool(annotations=COMMIT_WRITE)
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


@app.tool(annotations=COMMIT_WRITE)
def shared_ambition_decide(revision: Revision, decision: str, terms_digest: GoalDigest) -> dict[str, Any]:
    """Confirm the exact counteroffer or withdraw; no year or funds move."""
    with _session(write=True) as state:
        return execute(state,"shared_ambition_decide",dict(revision=revision,decision=decision,terms_digest=terms_digest))


@app.tool(annotations=READ)
def relationship_journey_status() -> dict[str, Any]:
    """Read the fictional relationship journey and available steps; never advance time."""
    with _session() as state:
        return relationship_journey_status_for(state)


@app.tool(annotations=READ)
def preview_relationship_journey(target_id: Annotated[str,Field(min_length=1,max_length=128)], step: Literal["invite_date","commit_relationship","withdraw"]) -> dict[str, Any]:
    """Preview an exact fictional invitation or withdrawal (divorce if married) and independent NPC response. Never assume consent."""
    with _session() as state:
        return relationship_journey_preview_for(state,target_id,step)


@app.tool(annotations=COMMIT_WRITE)
def relationship_journey_decide(revision: Revision, target_id: Annotated[str,Field(min_length=1,max_length=128)],
                                 step: Literal["invite_date","commit_relationship","withdraw"], offer_digest: GoalDigest) -> dict[str, Any]:
    """Commit only the displayed exact choice after explicit player confirmation. No year or money moves."""
    with _session(write=True) as state:
        return execute(state,"relationship_journey_decide",dict(revision=revision,target_id=target_id,step=step,offer_digest=offer_digest))

@app.tool(annotations=READ)
def recorded_event_evidence(revision: Revision,
    protagonist_id: Annotated[str,Field(min_length=1,max_length=200)],
    event_index: Annotated[int,Field(strict=True,ge=0,le=20000)],
    event_year: Annotated[int,Field(strict=True,ge=1800,le=5000)],
    expected_title: Annotated[str,Field(min_length=1,max_length=120)] | None = None,
    actor_id: Annotated[str,Field(min_length=1,max_length=200)] | None = None,
    participant_id: Annotated[str,Field(min_length=1,max_length=200)] | None = None) -> dict[str,Any]:
    """Read exact recorded event fields with current life identity and revision. Check recorded_posting for supported activity and budget amounts. Use its actor ID even after succession. Not a narration verifier. Do not infer agency from participation."""
    with _session() as state:
        if state.world is None:
            raise ValueError("Start a fictional life first.")
        return journal.recorded_event_evidence(state.world,state.revision,revision,protagonist_id,event_index,event_year,expected_title,actor_id,participant_id)

@app.tool(annotations=READ)
def npc_agency_status(target_id: Annotated[str,Field(min_length=1,max_length=128)] | None = None) -> dict[str,Any]:
    """Read bounded independent NPC goals, actual initiative history, or eligibility to enable. No time advances."""
    with _session() as state:
        return npc_agency_status_for(state,target_id)


@app.tool(annotations=COMMIT_WRITE)
def npc_agency_enable(revision: Revision) -> dict[str,Any]:
    """Only after explicit confirmation, activate independent NPC goals. They choose their own preferences; no year or money moves."""
    with _session(write=True) as state:
        return execute(state,"npc_agency_enable",dict(revision=revision))


@app.tool(annotations=READ)
def living_moment_status() -> dict[str, Any]:
    """Read the fictional outing catalog, remaining yearly proposals, and recent recorded moments."""
    with _session() as state:
        return living_moment_status_for(state)


@app.tool(annotations=READ)
def preview_living_moment(target_id: Annotated[str,Field(min_length=1,max_length=128)],
    activities: Annotated[list[Activity],Field(min_length=1,max_length=3)], mode: Mode,
    budget_cents: Annotated[int,Field(strict=True,ge=0,le=100000)]) -> dict[str,Any]:
    """Preview an exact within-year fictional outing (e.g. gym, healthy_dinner, movie). Resolve contact ID first. Show agenda, total fictional cost, duration and independent response before asking to confirm. No state change."""
    with _session() as state:
        return living_moment_preview_for(state,target_id,activities,mode,budget_cents)


@app.tool(annotations=COMMIT_WRITE)
def living_moment_decide(revision:Revision,target_id:Annotated[str,Field(min_length=1,max_length=128)],
    activities:Annotated[list[Activity],Field(min_length=1,max_length=3)],mode:Mode,
    budget_cents:Annotated[int,Field(strict=True,ge=0,le=100000)],offer_digest:GoalDigest) -> dict[str,Any]:
    """Only after explicit confirmation commit the exact previewed outing and NPC response. Accepted outings have measured fictional costs/effects; decline or alternative costs nothing. No year advances. Never invent an outing."""
    with _session(write=True) as state:
        return execute(state,"living_moment_decide",dict(revision=revision,target_id=target_id,activities=activities,mode=mode,budget_cents=budget_cents,offer_digest=offer_digest))


@app.tool(annotations=READ)
def life_action_catalog() -> dict[str, Any]:
    """Discover canonical intent mechanics, exact parameters and real alternatives. For careers read everyday availability.jobs path and preview_step. Refresh after each confirmed step. Read only; never invent actions."""
    with _session() as state:
        return _review_read(life_action_catalog_for(state))


@app.tool(annotations=READ)
def travel_preferences(target_id: Annotated[str,Field(min_length=1,max_length=128)], scope: Literal["local","domestic","international"]) -> dict[str, Any]:
    """Read a contact's model-derived fictional destination and activity preferences, not consent or invented memories."""
    with _session() as state:
        return travel_preferences_for(state,target_id,scope)


@app.tool(annotations=READ)
def preview_life_action(kind: Kind, parameters: dict[str, Any]) -> dict[str, Any]:
    """Preview structured everyday plans (including housing, care, courses, wedding, invoices), shared journeys or proposals using exactly the parameters from life_action_catalog. No write."""
    with _session() as state:
        return life_action_preview_for(state,kind,parameters)


@app.tool(annotations=COMMIT_WRITE)
def life_action_decide(revision: Revision,kind:Kind,parameters:dict[str,Any],offer_digest:GoalDigest) -> dict[str, Any]:
    """Only after explicit player confirmation commit the exact preview. Never invent acceptance, spend real money or advance a year."""
    with _session(write=True) as state:
        return execute(state,"life_action_decide",dict(revision=revision,kind=kind,parameters=parameters,offer_digest=offer_digest))


if __name__ == "__main__":
    app.run(transport="stdio")
