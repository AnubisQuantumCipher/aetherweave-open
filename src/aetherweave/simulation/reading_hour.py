"""Atomic reading hour. No invitation, debt, follow-up or scheduled future write."""
from __future__ import annotations

import hashlib
from aetherweave.models.state import ReadingHour

KIND = "reading_hour_v1"
TITLE = "Community reading hour"
ALLOW_ENTRY = True  # Compatible pause changes only this constant, never the reader.
NOTE = ("Free, once this year. Read for 60 minutes on your next activity day. "
        "One known local adult may independently read nearby, leave halfway or stay for a "
        "30-minute discussion. Only discussion uses an outing slot. No invitation or relationship points.")


def step():
    return {"kind": KIND, "subject": "reading", "minutes": 60, "amount_cents": 0}


def blocker(world):
    from .living_moments import _unavailable
    if not ALLOW_ENTRY:
        return "New reading hours are paused."
    actor = world.protagonist()
    if (_unavailable(actor, world.current_year) or actor.health.vitality < 30
            or world.current_year - actor.birth_year < 18 or not 1 <= len(actor.id) <= 128):
        return "Reading hours require an available adult with enough vitality for recreation."
    if len(world.reading_hours_v1) >= 64:
        return "Reading hour history is full."
    if any(r.actor_id == actor.id and r.year == world.current_year for r in world.reading_hours_v1):
        return "You already used this year's reading hour."
    return None


def _candidate(world, day):
    from . import living_moments as moments, living_relationships, personal_contracts

    player = world.protagonist()
    place = world.locations.get(player.location_id)
    if place is None or place.id != player.location_id:
        return None
    refused = moments.outing_refusals(world)
    for item in living_relationships.contacts(world):
        target = item["id"]
        npc = world.characters[target]
        if (not item["alive"] or item["age"] < 18 or target in refused or npc.id != target
                or npc.location_id != player.location_id):
            continue
        try:
            moments._participants(world, target, "social")
        except ValueError:
            continue
        if personal_contracts.calendar(world, target) < day:
            return npc
    return None


def _decision(world, npc):
    from .living_moments import relationship_barriers

    if npc is None:
        return "solo"
    incoming = world.graph.get(npc.id, world.protagonist_id)
    # Reading has openness affinity in the existing hobby catalog. A predicted
    # choice is not an assertion that the person already has this hobby.
    interested = npc.traits.openness > 0 or any(
        h.id == "reading" and h.engagement_level > 0 for h in npc.hobbies)
    if not interested or incoming is None or relationship_barriers(incoming):
        return "declined"
    # At minute 30, quiet reading ends. The discussion requires a second
    # independent decision. The first interval is never credited as joint.
    if npc.traits.extraversion < 0 or npc.health.stress_load >= .65 or npc.health.vitality < 40:
        return "withdrew"
    return "discussed"


def project(world, day):
    reason = blocker(world)
    if reason:
        raise ValueError(reason)
    npc = _candidate(world, day)
    return ReadingHour(step_index=len(world.event_log) + 1, year=world.current_year, day=day,
                       actor_id=world.protagonist_id, contact_id=npc.id if npc else None,
                       outcome=_decision(world, npc))


def description(row):
    return {
        "solo": "You read independently for the full hour.",
        "declined": "A local contact opted out. You read independently for the full hour.",
        "withdrew": "A local reader left after 30 minutes of quiet reading. You finished alone. No discussion.",
        "discussed": "After 30 minutes of quiet reading, you and a local reader completed a 30-minute discussion."
    }[row.outcome]


def receipt(world, row, *, settled):
    result = {"actor_id": row.actor_id, "year": row.year, "day": row.day, "settled": settled,
              "outcome": row.outcome, "minutes": 60, "contact_minutes": row.contact_minutes,
              "discussion_minutes": row.shared_minutes, "cost_cents": 0}
    if row.contact_minutes:
        result.update(contact_id=row.contact_id, contact_name=world.characters[row.contact_id].name[:160])
    if settled:
        result.update(step_index=row.step_index, plan_index=row.step_index-1, completion_index=row.step_index+1)
    return result


def tag(row):
    return KIND + ":" + hashlib.sha256(row.model_dump_json().encode()).hexdigest()


def index_records(world):
    """Bind a strict reader fence to the existing ordered activity chain."""
    records = {}
    seen = set()
    previous = 0
    for row in world.reading_hours_v1:
        i = row.step_index
        key = row.actor_id, row.year
        if (world.schema_version != 2 or not previous < i < len(world.event_log)-1
                or key in seen or (row.outcome == "solo") != (row.contact_id is None)):
            raise ValueError("Invalid reading hour position or participant.")
        event = world.event_log[i]
        if (event.origin != "rule:everyday_agency" or event.actor_id != row.actor_id
                or event.year != row.year or event.title != TITLE
                or event.tags[:3] != ["everyday_agency", "step", tag(row)]):
            raise ValueError("Unlinked reading hour evidence.")
        if row.contact_id is not None:
            npc = world.characters.get(row.contact_id)
            if (npc is None or npc.id != row.contact_id or npc.id == row.actor_id
                    or row.year - npc.birth_year < 18
                    or (npc.death_year is not None and npc.death_year < row.year)):
                raise ValueError("Invalid historical reading contact.")
        records[i] = row
        seen.add(key)
        previous = i
    return records


def participants(row):
    return [row.actor_id, row.contact_id] if row.shared_minutes else [row.actor_id]
