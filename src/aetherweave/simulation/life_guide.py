"""A read-only, bounded guide derived from the player's committed world.

The guide recommends a small subset of already-offered plans. It cannot
advance time, spend simulated resources, issue a promise, or invent an
earlier outcome. The authoritative plan validator still decides writes.
"""
from __future__ import annotations

from aetherweave.models import WorldState

MAX_GUIDED = 3


def guide(world: WorldState, choices: list[dict], path: dict) -> dict:
    char = world.protagonist()
    age = world.current_year - char.birth_year
    recent = path.get("recent", [])
    first = age == 5 and not any(e.origin == "rule:engine" and
        e.category == "decision" and e.actor_id == char.id and "player_action" in e.tags
        for e in world.event_log)
    phase = "first_year" if first else "returning" if recent else "unmeasured_history"
    if char.death_year is not None:
        phase = "ended"

    title = {
        "first_year": "Your first year",
        "returning": "Pick up your life",
        "unmeasured_history": "Continue your saved world",
        "ended": "Remember this life",
    }[phase]
    if phase == "first_year":
        note = "Choose how to spend your first fictional year. Every offered plan advances one year only after you select it."
    elif phase == "returning":
        note = "You are back in your saved world. Read the last measured change, or choose the next year when you want to."
    elif phase == "unmeasured_history":
        note = "This life predates measured choices, or has none yet. Recorded older memories remain; outcomes are not invented."
    else:
        note = "This character's life has ended. You can review their measured choices and return to the life card for eligible heirs."

    by_id = {choice["id"]: choice for choice in choices}
    bonds = [c["id"] for c in choices if c["id"].startswith("bond:")]
    recommended: list[str] = []
    def add(key: str) -> None:
        if key in by_id and key not in recommended and len(recommended) < MAX_GUIDED:
            recommended.append(key)

    if phase != "ended":
        if first:
            # Distinct visible choices: a real person, health, education/
            # friendship or rest; never force a particular story.
            add(bonds[0] if bonds else "family_time")
            add("health_focus")
            add("social_time")
        else:
            if char.health.stress_load >= 0.55 or char.health.vitality < 60.0:
                add("restore_balance")
            if char.finances.debt_principal > char.finances.liquid_savings:
                add("financial_focus")
            add("education_study")
            add(bonds[0] if bonds else "family_time")
            add("career_push")
        for key in ("health_focus", "family_time", "social_time", "restore_balance", "financial_focus", "education_work"):
            add(key)
        for choice in choices:
            add(choice["id"])

    # Memory lead from a *recorded* decision participant or living
    # relationship event, not from shared surname or a generated sentence.
    memory = None
    for idx in range(len(world.event_log) - 1, max(-1, len(world.event_log)-129), -1):
        e = world.event_log[idx]
        if e.actor_id != char.id or e.year > world.current_year:
            continue
        if e.origin == "rule:engine" and e.category == "decision" and "player_action" in e.tags:
            pass
        elif e.origin == "rule:living_relationships" and "living_relationship" in e.tags:
            pass
        else:
            continue
        for target in e.involved:
            if target == char.id or target not in world.characters:
                continue
            if not (world.graph.get(char.id, target) or world.graph.get(target, char.id)):
                continue
            contact = world.characters[target]
            memory = {"target_id": target, "name": contact.name, "event_index": idx,
                      "year": e.year, "title": e.title, "scope": "recorded participant, not a guessed reaction"}
            break
        if memory is not None:
            break
    return {"phase": phase, "title": title, "note": note,
            "recommended_choice_ids": recommended,
            "memory_lead": memory, "saved_year": world.current_year,
            "recent_evidence": recent[0] if recent else None,
            "read_only": True, "all_choices_available": bool(choices)}
