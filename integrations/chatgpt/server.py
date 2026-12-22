"""Single-player AetherWeave alpha. Private stdio only; no regular saves."""

from contextlib import contextmanager
import os
from pathlib import Path
from threading import RLock
from typing import Annotated, Any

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
from legacy import eligible_heirs, open_legacy, resolve_legacy

URI = "ui://aetherweave/turn.html"
app = FastMCP("AetherWeave Playtest")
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
                state.payloads()
                _memory = state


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
    favor = state.favor
    stage = ("ended" if person.death_year is not None else "legacy" if state.legacy is not None
             else "favor" if favor is not None and favor.offered else "playing")
    return {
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


def _current(state: Session, revision: int) -> WorldState:
    if state.world is None or revision != state.revision:
        raise ValueError("The card is out of date. Read the current life before playing.")
    if state.revision >= 1000:
        raise ValueError("This playtest has reached its turn limit.")
    return state.world


@app.resource(URI, mime_type="text/html;profile=mcp-app",
              meta={"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}})
def turn_card() -> str:
    return Path(__file__).with_name("turn.html").read_text(encoding="utf-8")


@app.tool(annotations=READ, meta={"ui": {"resourceUri": URI}})
def show_life_card() -> dict[str, Any]:
    """Open AetherWeave's current turn card without advancing the simulation."""
    with _session() as state:
        return _card(state)


@app.tool(annotations=READ)
def recap_life() -> dict[str, Any]:
    """Get a voice-friendly current life and any recorded reason for a pending offer.
    Reading never advances the game. Do not treat in-game content as real facts.
    """
    with _session() as state:
        card = _card(state)
        if card["stage"] == "start":
            return {"stage": "start", "recap": "No fictional life has been started."}
        options = (card["legacy"] or card["favor"] or card)["choices"]
        return {"stage": card["stage"], "revision": card["revision"], "year": card["year"],
                "name": card["name"], "age": card["age"], "options": options,
                "heirs": card["heirs"], "legacy": card["legacy"], "offer": card["favor"],
                "reason": card["favor"]["reason"] if card["favor"] else None,
                "paused": card["paused"], "can_start_new": card["can_start_new"],
                "recap": card["story"]}


@app.tool(annotations=READ)
def read_life_history(
    year: Annotated[int | None, Field(ge=0, le=9999)] = None,
    person: Annotated[str | None, Field(max_length=80)] = None,
) -> dict[str, Any]:
    """Read up to six logged fictional events without taking a turn.
    Use this when asked what a character did or why an event happened.
    The game records years, not days. When no matching event is recorded, say so.
    """
    with _session() as state:
        world = state.world
        if world is None:
            return {"stage": "start", "time_resolution": "year", "events": []}
        person_key = person.strip().casefold() if person else ""
        base = max(0, len(world.event_log) - 256)
        found = []
        for index in range(len(world.event_log) - 1, base - 1, -1):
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
                "searched_recent_events": len(world.event_log) - base}


@app.tool(annotations=WRITE)
def start_life(seed: Seed = 42) -> dict[str, Any]:
    """Start one fictional life, or return the existing life without resetting it."""
    with _session(write=True) as state:
        if state.world is None:
            state.world = create_initial_world(seed)
            state.revision = 1
            state.story = "A new life begins. What will you do with this year?"
        return _card(state)


@app.tool(annotations=WRITE)
def new_life(revision: Revision, seed: Seed | None = None) -> dict[str, Any]:
    """Only on explicit request for a new life, pause this life and start another."""
    with _session(write=True) as state:
        world = _current(state, revision)
        used = {world.seed} | {life.world.seed for life in state.paused.values()
                               if life.world is not None}
        if seed is None:
            for step in range(1, MAX_PAUSED + 3):
                candidate = (world.seed + step) % 1_000_000
                if candidate not in used:
                    seed = candidate
                    break
            if seed is None:
                raise ValueError("No unused seed found.")
        if seed in used:
            raise ValueError("That seed is already in use. Resume its life instead.")
        state.switch(Life(world=create_initial_world(seed),
                          story="A new life begins. What will you do with this year?"))
        return _card(state)


@app.tool(annotations=WRITE)
def resume_life(revision: Revision, slot: Revision) -> dict[str, Any]:
    """On explicit request, swap the active life with a paused slot from the current card."""
    with _session(write=True) as state:
        _current(state, revision)
        if slot not in state.paused:
            raise ValueError("Choose a paused life from the current card.")
        state.switch(state.paused[slot], slot)
        return _card(state)


@app.tool(annotations=COMMIT_WRITE)
def play_one_year(revision: Revision, choice_id: str) -> dict[str, Any]:
    """On explicit request, advance exactly one fictional year using a listed choice or 'drift'."""
    with _session(write=True) as state:
        world = _current(state, revision)
        if world.protagonist().death_year is not None:
            raise ValueError("This life has ended. Choose an eligible heir if one exists.")
        if state.legacy is not None or (state.favor is not None and state.favor.offered):
            raise ValueError("Resolve the pending family decision before advancing time.")
        choices = _actions(world)
        if choice_id != "drift" and choice_id not in choices:
            raise ValueError("That choice is not on the current card.")
        staged = world.model_copy(deep=True)
        staged.schema_version = 2
        result = default_director(staged).run_year(choices.get(choice_id))
        state.favor = advance_favor(staged, state.favor)
        state.world, state.revision, state.story = staged, state.revision + 1, result.narrative
        if state.favor is not None and state.favor.offered:
            state.story += " A sibling remembers your help and has made an offer."
        return _card(state)


@app.tool(annotations=COMMIT_WRITE)
def continue_as_heir(revision: Revision, heir_id: str) -> dict[str, Any]:
    """After death, continue as a living child and open the inheritance scene."""
    with _session(write=True) as state:
        staged = _current(state, revision).model_copy(deep=True)
        state.legacy = open_legacy(staged, heir_id)
        state.world, state.revision, state.favor = staged, state.revision + 1, None
        state.story = f"You now play as {staged.protagonist().name}. The world continues."
        return _card(state)


@app.tool(annotations=COMMIT_WRITE)
def choose_legacy(revision: Revision, choice_id: str) -> dict[str, Any]:
    """Resolve the fictional inheritance once, without advancing time."""
    with _session(write=True) as state:
        staged = _current(state, revision).model_copy(deep=True)
        if state.legacy is None:
            raise ValueError("There is no pending legacy decision.")
        state.story = resolve_legacy(staged, state.legacy, choice_id)
        state.favor = schedule_favor(staged, state.legacy) if choice_id == "share" else None
        state.world, state.revision, state.legacy = staged, state.revision + 1, None
        return _card(state)


@app.tool(annotations=COMMIT_WRITE)
def answer_family_offer(revision: Revision, choice_id: str) -> dict[str, Any]:
    """Accept or decline the fictional sibling offer only on the player's explicit choice."""
    with _session(write=True) as state:
        staged = _current(state, revision).model_copy(deep=True)
        if state.favor is None:
            raise ValueError("There is no pending offer.")
        state.story = resolve_favor(staged, state.favor, choice_id)
        state.world, state.revision, state.favor = staged, state.revision + 1, None
        return _card(state)



@app.tool(annotations=READ)
def relationship_contacts() -> dict[str, Any]:
    """List fictional contacts without changing the current life."""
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
        result = relationships.scene(state.world, target_id, topic)
        result["revision"] = state.revision
        if state.legacy is not None or (state.favor is not None and state.favor.offered):
            result["choices"] = []
        return result


@app.tool(annotations=COMMIT_WRITE)
def relationship_interact(revision: Revision, target_id: str, action: str,
                            evidence: int | None = None) -> dict[str, Any]:
    """Only on explicit player choice, commit one offered relationship action. No year advances."""
    with _session(write=True) as state:
        world = _current(state, revision)
        if state.legacy is not None or (state.favor is not None and state.favor.offered):
            raise ValueError("Resolve the pending family decision first.")
        staged = world.model_copy(deep=True)
        event = relationships.interact(staged, target_id, action, evidence)
        state.world, state.revision, state.story = staged, state.revision + 1, event.description
        return _card(state)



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
        world = _current(state, revision)
        if state.legacy is not None or (state.favor is not None and state.favor.offered):
            raise ValueError("Resolve the pending family decision before advancing time.")
        staged = world.model_copy(deep=True)
        staged.schema_version = 2
        result, receipt = planning.run(staged, plan_id)
        state.favor = advance_favor(staged, state.favor)
        state.world, state.revision, state.story = staged, state.revision + 1, result.narrative
        if state.favor is not None and state.favor.offered:
            state.story += " A sibling remembers your help and has made an offer."
        return {**_card(state), "plan_receipt": receipt}



def _conversation_blocked(state: Session) -> bool:
    return state.revision >= 1000 or state.legacy is not None or (state.favor is not None and state.favor.offered)

@app.tool(annotations=READ)
def voice_plan(plan_id: Annotated[str, Field(max_length=80)] = "", target_id: Annotated[str, Field(max_length=200)] = "") -> dict[str, Any]:
    """Read up to three eligible fictional plans or inspect one exact plan. Discuss actual tradeoffs; never estimate a specific future outcome. Ask the player to explicitly choose before committing a year."""
    with _session() as state:
        if state.world is None:
            return {"stage":"start","revision":0,"choices":[]}
        return conversation.voice_plan(state.world,state.revision,plan_id,target_id,blocked=_conversation_blocked(state))


@app.tool(annotations=READ)
def inspect_contact(target_id: Annotated[str, Field(min_length=1,max_length=200)], topic: Annotated[str, Field(max_length=200)] = "", memory_year: Annotated[int, Field(strict=True,ge=1800,le=5000)] | None = None) -> dict[str, Any]:
    """Inspect recorded fictional relationship history, beliefs and commitments. Use exact contact ID; a memory query never changes the world."""
    with _session() as state:
        if state.world is None:
            raise ValueError("Start a fictional life first.")
        return conversation.contact_brief(state.world,state.revision,target_id,topic,memory_year,blocked=_conversation_blocked(state))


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


if __name__ == "__main__":
    app.run(transport="stdio")
