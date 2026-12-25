"""A read-only, bounded guide derived from the player's committed world.

The guide recommends a small subset of already-offered plans. It cannot
advance time, spend simulated resources, issue a promise, or invent an
earlier outcome. The authoritative plan validator still decides writes.
"""
from __future__ import annotations

from aetherweave.models import WorldState
from aetherweave.simulation import living_relationships as relationships

MAX_GUIDED = 3



def due_promises(world: WorldState) -> list[dict]:
    """Read only this actor's due promises. The scene owns all action eligibility."""
    if (not relationships._live(world, world.protagonist_id)
            or len(world.event_log) >= relationships.MAX_EVENTS):
        return []
    pending = relationships._pending(world)
    if len(pending) > relationships.MAX_PENDING:
        raise ValueError("Invalid commitment ledger.")
    result = []
    for index, event in pending.items():
        if (event.actor_id != world.protagonist_id or event.year + 1 != world.current_year
                or len(event.involved) != 2 or event.involved[0] != world.protagonist_id
                or event.impacts.get("due_year") != world.current_year):
            continue
        target = event.involved[1]
        if not relationships._known(world, target) or not relationships._live(world, target):
            continue
        scene = relationships.scene(world, target)
        options = {c["id"]: c for c in scene["choices"] if c["evidence"] == index}
        name = scene["name"][:160]
        prefix = f"Promise #{index} to {name} is due in {world.current_year}. "
        done = options.get("keep_promise", {}).get("completion_index")
        if done is not None:
            note = (f"Outing #{done} is complete. Confirm the separate acknowledgment "
                    "before advancing or the promise may be missed. No extra time or cost.")
            if scene.get("outing_boundary"):
                note = (f"Outing #{done} is complete. You may acknowledge it separately. "
                        "Respect the later refusal. Otherwise the promise closes without penalty.")
        elif scene.get("outing_boundary"):
            note = "Respect the refusal. The promise closes without penalty at year end."
        elif "close_promise" in options and "social" not in scene["outing_options"]["modes"]:
            note = "No social outing is currently available. You may close without penalty before advancing."
        elif "close_promise" in options:
            note = ("Annual bonding cannot keep it. Preview a social outing together. "
                    "If accepted and completed, separately acknowledge it before advancing "
                    "or it may be missed. You can also close without penalty.")
        else:
            note = "Check the contact's current options before advancing. It may be missed."
        result.append({"event_index": index, "year": event.year, "due_year": world.current_year,
                       "target_id": target, "name": name, "completion_index": done,
                       "note": prefix + note, "review_tool": "relationship_scene",
                       "review_action": "keep_promise" if done is not None else None})
    return result


def _moment(world: WorldState, choices: list[dict], memory: dict | None) -> dict:
    """One bounded, evidence-linked reason to return. No new event or decision."""
    actor = world.protagonist_id
    year = world.current_year
    if world.protagonist().death_year is not None:
        return {"headline": "This life ended. Review its recorded history.", "evidence": None, "contact": None}
    if len(world.event_log) > relationships.MAX_EVENTS:
        return {"headline": "The historical evidence limit has been reached.", "evidence": None, "contact": None}

    # A pending commitment is the strongest near-term hook; read the exact
    # promise and keep/break options on its contact scene before acting.
    pending = []
    for idx, event in relationships._pending(world).items():
        if len(event.involved) != 2 or event.involved[0] != actor:
            continue
        target = event.involved[1]
        if not relationships._known(world, target) or not relationships._live(world, target):
            continue
        due = int(event.impacts["due_year"])
        if due < year:
            continue
        pending.append((due, idx, target, event))
    if pending:
        due, idx, target, event = min(pending, key=lambda p: (p[0], p[1]))
        name = world.characters[target].name
        when = "this year" if due == year else f"in {due}"
        return {"headline": f"Your recorded promise to {name} is due {when}. Review it before choosing your next year.",
                "evidence": {"event_index": idx, "year": event.year, "title": event.title},
                "contact": {"target_id": target, "name": name}, "kind": "promise"}

    from .life_extensions import intentions, pregnancy_records
    family = [r for r in pregnancy_records(world) if r["actor_id"] == actor and r["status"] == "pregnant"]
    if family:
        r = family[-1]; e=world.event_log[r["event_index"]]
        return {"headline": "Your fictional pregnancy is recorded. A later explicitly committed year can resolve it; no birth has happened yet.",
                "evidence": {"event_index":r["event_index"],"year":e.year,"title":e.title},
                "contact": {"target_id":r["partner_id"],"name":world.characters[r["partner_id"]].name},
                "kind":"family_plan"}
    personal = intentions(world,actor)
    if personal:
        t = max(personal,key=lambda x:x["event_index"]); e=world.event_log[t["event_index"]]
        return {"headline": f"You confirmed a {t['domain']} intention in {t['year']}. Review measured progress and choose what to protect next.",
                "evidence":{"event_index":t["event_index"],"year":e.year,"title":e.title},
                "contact":None,"kind":"personal_intention"}

    # Latest annual NPC initiative or major causal event, not an old repeated
    # reflection. Read only a bounded recent window and current/previous year.
    for idx in range(len(world.event_log)-1, max(-1, len(world.event_log)-129), -1):
        event = world.event_log[idx]
        if event.year not in (year, year-1):
            continue
        tags = set(event.tags)
        is_initiative = event.origin == "rule:npc_agency" and "initiative" in tags
        from .personal_contracts import accepted_contract
        if not is_initiative and not accepted_contract(event) and not tags.intersection({"death", "loss", "marriage", "birth", "betrayal", "inheritance", "kept", "broken", "missed"}):
            continue
        # Include only known contacts, or the protagonist's own recorded event.
        parties = set(event.involved) | ({event.actor_id} if event.actor_id else set())
        targets = sorted(t for t in parties if relationships._known(world, t))
        if actor not in parties and not targets:
            continue
        target = targets[0] if targets else None
        headline = event.description[:320]
        if is_initiative:
            track = next((g for g in (world.npc_agency.tracks if world.npc_agency else [])
                          if any(r.event_index == idx for r in g.initiatives)), None)
            if track is None:
                continue
            name = world.characters[track.actor_id].name
            initiative = next(r for r in track.initiatives if r.event_index == idx)
            kind = track.skill_id if track.kind == "skill" else track.kind
            headline = f"{name}: {kind} goal, recorded outcome {initiative.status.replace('_', ' ')}. {event.description[:220]}"
        return {"headline": headline, "evidence": {"event_index": idx, "year": event.year, "title": event.title},
                "contact": {"target_id": target, "name": world.characters[target].name} if target else None,
                "kind": "initiative" if is_initiative else "recorded_event"}
    if memory:
        return {"headline": f"You have a recorded moment with {memory['name']} from {memory['year']}. Recall it, or choose a new direction.",
                "evidence": {k: memory[k] for k in ("event_index", "year", "title")},
                "contact": {"target_id": memory["target_id"], "name": memory["name"]}, "kind": "memory"}
    bond = next((c for c in choices if c.get("target_id") is not None and c["id"].startswith("bond:")), None)
    if bond is not None:
        name = world.characters[bond["target_id"]].name
        return {"headline": f"Start with one person. Talk to {name}, see what is actually available, and make your first choice when ready.",
                "evidence": None, "contact": {"target_id": bond["target_id"], "name": name}, "kind": "opening"}
    return {"headline": "Choose a direction for the next year, or explore the saved life.", "evidence": None, "contact": None, "kind": "opening"}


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
            if char.health.stress_load >= 0.55:
                add("restore_balance")
            if char.health.vitality < 60.0 or char.health.mental_stability < 60.0:
                add("health_focus")
            goal = world.shared_ambition
            if goal is not None and goal.status == "active" and goal.current_terms.protagonist_id == char.id:
                add("financial_focus")
                add("bond:" + goal.current_terms.participant_id)
            if char.finances.debt_principal > 0 or (age >= 18 and char.finances.liquid_savings < 10000):
                add("financial_focus")
            # Do not always front-load higher education or the first contact.
            # A recorded due promise is more relevant than an arbitrary bond.
            due_targets = sorted({e.involved[1] for e in relationships._pending(world).values()
                                  if len(e.involved) == 2 and e.involved[0] == char.id
                                  and int(e.impacts["due_year"]) == world.current_year})
            for target in due_targets:
                add("bond:" + target)
            last = recent[0].get("plan_id") if recent else None
            if last is None and recent and recent[0].get("title") == "Career decision":
                last = "career_push"
            priorities = ["financial_focus", "career_push", "education_study", "social_time",
                          bonds[0] if bonds else "family_time"]
            for key in priorities:
                if key != last:
                    add(key)
            add(last or "")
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
            "memory_lead": memory, "moment": _moment(world, choices, memory), "saved_year": world.current_year,
            "recent_evidence": recent[0] if recent else None,
            "read_only": True, "all_choices_available": bool(choices)}
