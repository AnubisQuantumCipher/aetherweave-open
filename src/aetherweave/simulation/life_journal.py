"""Read-only portable fictional journal and explicitly requested recap.

Cursors are consistency checks, not signatures or authorization. The transport
must resolve the authenticated player's committed world before calling these
functions. Nothing in this module schedules work or changes a save.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from aetherweave.models import WorldState
from aetherweave.models.family import FamilyTree
from aetherweave.simulation import living_relationships

MAX_EVENTS = living_relationships.MAX_EVENTS
MAX_PAGE = 20
MAX_CHARACTERS = 4096
MAX_EDGES = 100_000
_CURSOR = re.compile(r"(recap|journal):([1-9][0-9]{0,3}):(-1|[0-9]{1,5}):([0-9a-f]{64})")


def _validate(world: WorldState, revision: int) -> None:
    if type(revision) is not int or not 1 <= revision <= 1000:
        raise ValueError("Invalid committed revision.")
    if (len(world.event_log) > MAX_EVENTS or len(world.characters) > MAX_CHARACTERS
            or len(world.graph.edges) > MAX_EDGES):
        raise ValueError("Journal evidence capacity exceeded.")
    if any(e.year > world.current_year for e in world.event_log):
        raise ValueError("Future-dated event cannot be treated as committed history.")


def _fingerprint(world: WorldState, end: int) -> str:
    # Stable across save/restart, but sensitive to changes in consumed history.
    h = hashlib.sha256()
    identity = [world.seed, world.protagonist_id,
                world.protagonist().birth_year]
    h.update(json.dumps(identity, ensure_ascii=True).encode())
    for event in world.event_log[:end + 1]:
        h.update(b"\n")
        h.update(json.dumps(json.loads(event.model_dump_json()), sort_keys=True,
                            separators=(",", ":"), ensure_ascii=True).encode())
    return h.hexdigest()


def _snapshot(world: WorldState) -> str:
    # Journal pages must all describe the exact same committed world.
    data = json.loads(world.model_dump_json())
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=True).encode()).hexdigest()


def _cursor(world: WorldState, revision: int, mode: str, after: int) -> str:
    digest = _snapshot(world) if mode == "journal" else _fingerprint(world, after)
    return f"{mode}:{revision}:{after}:{digest}"


def _position(world: WorldState, revision: int, mode: str, cursor: str | None) -> int:
    if cursor is None:
        return -1
    if type(cursor) is not str or len(cursor) > 100:
        raise ValueError("Invalid journal cursor; refresh the active life.")
    match = _CURSOR.fullmatch(cursor)
    if match is None:
        raise ValueError("Invalid journal cursor; refresh the active life.")
    kind, old_revision, old_after, digest = match.groups()
    previous, after = int(old_revision), int(old_after)
    if (kind != mode or previous > revision or not -1 <= after < len(world.event_log)
            or (mode == "journal" and previous != revision)):
        raise ValueError("Cursor is stale or belongs to another view; refresh the active life.")
    expected = _snapshot(world) if mode == "journal" else _fingerprint(world, after)
    if digest != expected:
        raise ValueError("Cursor does not match this life's recorded history.")
    return after


def _identity(world: WorldState, revision: int) -> dict[str, Any]:
    p = world.protagonist()
    return {"fictional": True, "revision": revision, "year": world.current_year,
            "protagonist_id": p.id, "name": p.name[:120],
            "age": (p.death_year if p.death_year is not None else world.current_year) - p.birth_year,
            "time_resolution": "year"}


def _commitments(world: WorldState) -> list[dict[str, Any]]:
    # Use the same resolution logic as the authoritative relationship domain.
    pending = living_relationships._pending(world)
    result = []
    for index, event in pending.items():
        if (event.year > world.current_year or len(event.involved) != 2
                or event.involved[0] != world.protagonist_id):
            continue
        other = world.characters.get(event.involved[1])
        due = event.impacts.get("due_year")
        if other is None or due is None or not float(due).is_integer():
            continue
        result.append({"event_index": index, "recorded_year": event.year,
                       "contact_id": other.id, "contact_name": other.name[:120],
                       "due_year": int(due), "status": "recorded_open_commitment"})
        if len(result) == living_relationships.MAX_PENDING:
            break
    return result


def life_recap(world: WorldState, revision: int, cursor: str | None = None,
               opt_in: bool = False) -> dict[str, Any]:
    """Report meaningful committed events and upcoming promises, never age.

    Only an explicit opt-in read reports content. Retain the returned cursor
    to poll for new records; on a generation switch, refresh intentionally.
    """
    _validate(world, revision)
    if opt_in is not True:
        return {"status": "opt_in_required", "fictional": True,
                "events": [], "upcoming_commitments": [], "next_cursor": None}
    after = _position(world, revision, "recap", cursor)
    page = living_relationships.world_updates(world, after)
    commitments = _commitments(world)
    return {**_identity(world, revision), "status": "ok",
            "events": page["events"], "upcoming_commitments": commitments,
            "has_more": page["has_more"],
            "next_cursor": _cursor(world, revision, "recap", page["cursor"]),
            "new_events": bool(page["events"]),
            "note": "Recorded fictional events only. Open commitments are not future events. Reading never advances time."}


def life_journal(world: WorldState, revision: int, cursor: str | None = None,
                 limit: int = 12) -> dict[str, Any]:
    """Export a page of recorded history at a pinned committed revision.

    Includes previous generations' committed event records, not raw save data,
    private account metadata, raw secret/hook ledgers or inferred memories.
    """
    _validate(world, revision)
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("Journal page size must be between 1 and 20.")
    after = _position(world, revision, "journal", cursor)
    entries = []
    has_more = False
    for index in range(after + 1, len(world.event_log)):
        event = world.event_log[index]
        if event.year > world.current_year:
            continue
        if len(entries) == limit:
            has_more = True
            break
        cause_id = event.cause_id
        cause = None
        if cause_id is not None and 0 <= cause_id < index:
            source = world.event_log[cause_id]
            if source.year <= event.year:
                cause = {"event_index": cause_id, "year": source.year,
                         "title": source.title[:120]}
        actor = event.actor_id if event.actor_id in world.characters else None
        participants = list(dict.fromkeys(pid for pid in event.involved if pid in world.characters))
        entries.append({**living_relationships.aspiration_review(world, index),
                        "event_index": index, "year": event.year,
                        "title": event.title[:120], "description": event.description[:500],
                        "origin": event.origin[:120], "category": event.category,
                        "actor_id": actor, "recorded_participant_ids": participants[:20],
                        "participants_truncated": len(participants) > 20,
                        "scope": ("player_involved" if world.protagonist_id in participants
                                  or actor == world.protagonist_id else "world_history"),
                        "cause": cause})
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    ancestors = tree.lineage_of(world.protagonist_id)
    descendants = tree.descendants_of(world.protagonist_id)

    def people(ids: list[str]) -> list[dict[str, Any]]:
        return [{"id": cid, "name": world.characters[cid].name[:120],
                 "birth_year": world.characters[cid].birth_year,
                 "death_year": world.characters[cid].death_year}
                for cid in ids[:24] if cid in world.characters]

    next_after = entries[-1]["event_index"] if entries else after
    return {**_identity(world, revision), "format": "aetherweave-life-journal-v1",
            "events": entries, "has_more": has_more,
            "next_cursor": _cursor(world, revision, "journal", next_after) if has_more else None,
            "family": {"ancestors": people(ancestors), "descendants": people(descendants),
                       "truncated": len(ancestors) > 24 or len(descendants) > 24},
            "note": "Fictional recorded history, not a restore archive or authenticated document. World history does not establish that the protagonist participated."}


def _recorded_posting(world: WorldState, index: int) -> dict[str, Any]:
    """One actor's recorded entry only. Never project a plan total as another debit."""
    from . import everyday_agency as agency, personal_contracts as contracts, rental
    from .lifecycle_contract import _BUDGET_FIELDS, verify_budget_receipt

    event = world.event_log[index]
    actor = event.actor_id
    if world.schema_version != 2 or actor not in world.characters or event.involved != [actor]:
        return {}
    person = world.characters[actor]
    if event.year < person.birth_year + 18 or (person.death_year is not None and event.year > person.death_year):
        return {}
    if event.origin == agency.ORIGIN and event.tags[:3] == ["everyday_agency", "step", "v1"]:
        agency.validate_committed_world(world)
        kind = json.loads(event.tags[4])["kind"]
        allowed = {contracts.COUNT: tuple(contracts.COUNT_EFFECTS), "course": ("certified",),
                   "pay_bill": (), rental.RENT: ()}
        if kind not in allowed:
            return {}
        fields = ("spent_cents", "minutes") + allowed[kind]
        note = "One recorded activity. Do not count the plan summary or a later budget as another payment."
    elif (event.origin == "agent:finances" and event.category == "world" and
          event.tags in (["finance", "household_budget_v2"], ["finance", rental.BUDGET])):
        kind = event.tags[1]
        fields = _BUDGET_FIELDS
        if kind == rental.BUDGET:
            fields += ("full_essential_cents", "prepaid_rent_cents", "rent_step_index")
        if set(event.impacts) != set(fields) or event.year >= world.current_year:
            return {}
        count = sum(e.actor_id == actor and e.year == event.year and e.origin == "agent:finances"
                    and e.tags in (["finance", "household_budget_v2"], ["finance", rental.BUDGET])
                    for e in world.event_log)
        if count != 1:
            raise ValueError("Ambiguous annual budget evidence.")
        verify_budget_receipt(event)
        agency.validate_committed_world(world)  # Includes rent linkage and actor/year checks.
        note = ("Annual allocation only. Opening cash already reflects prior payments. "
                "Other events may change balances outside this posting.")
    else:
        return {}
    if any(type(event.impacts[k]) not in (int, float) or not float(event.impacts[k]).is_integer()
           for k in fields):
        raise ValueError("Recorded posting requires exact integer fields.")
    return {"recorded_posting": {"kind": kind, "actor_id": actor, "event_index": index,
            "year": event.year, "current_protagonist": actor == world.protagonist_id,
            "amounts": {k: int(event.impacts[k]) for k in fields}, "note": note}}


def recorded_event_evidence(world: WorldState, committed_revision: int, revision: int,
                            protagonist_id: str, event_index: int, event_year: int,
                            expected_title: str | None = None, actor_id: str | None = None,
                            participant_id: str | None = None) -> dict[str, Any]:
    """Check exact recorded fields, not the truth of arbitrary narration."""
    _validate(world, committed_revision)
    if type(revision) is not int or revision != committed_revision:
        raise ValueError("Stale evidence revision; refresh the committed life.")
    if type(protagonist_id) is not str or protagonist_id != world.protagonist_id:
        raise ValueError("Evidence belongs to a different active character.")
    if type(event_index) is not int or not 0 <= event_index < len(world.event_log):
        raise ValueError("No recorded event at that index.")
    event = world.event_log[event_index]
    if type(event_year) is not int or event_year != event.year:
        raise ValueError("Recorded event year differs.")
    actual_actor = event.actor_id if event.actor_id in world.characters else None
    participants = list(dict.fromkeys(pid for pid in event.involved if pid in world.characters))
    checks = ["revision", "protagonist_id", "event_index", "event_year"]
    if expected_title is not None:
        if type(expected_title) is not str or not 1 <= len(expected_title) <= 120 or expected_title != event.title[:120]:
            raise ValueError("Recorded displayed title differs.")
        checks.append("displayed_title")
    if actor_id is not None:
        if type(actor_id) is not str or not actor_id or actor_id != actual_actor:
            raise ValueError("Recorded event actor differs or is unknown.")
        checks.append("actor_id")
    if participant_id is not None:
        if type(participant_id) is not str or not participant_id or participant_id not in participants:
            raise ValueError("Claimed participant is not recorded in this event.")
        checks.append("participant_id")
    cause = None
    if type(event.cause_id) is int and 0 <= event.cause_id < event_index:
        source = world.event_log[event.cause_id]
        if source.year <= event.year:
            cause = {"event_index": event.cause_id, "year": source.year, "title": source.title[:120]}
    return {**_identity(world, committed_revision), "status": "recorded_fields_match",
            "read_only": True, "checked_fields": checks,
            "event": {**living_relationships.aspiration_review(world, event_index),
                     **_recorded_posting(world, event_index),
                     "event_index": event_index, "year": event.year, "title": event.title[:120],
                     "title_truncated": len(event.title) > 120, "description": event.description[:500],
                     "description_truncated": len(event.description) > 500, "origin": event.origin[:120],
                     "category": event.category, "actor_id": actual_actor,
                     "recorded_participant_ids": participants[:20],
                     "participants_truncated": len(participants) > 20, "cause": cause},
            "note": "Only these recorded fictional fields were checked. Participation is not agency; a causal reference is a recorded link, not proof of motives. No natural-language statement, future outcome, human consent, or authentic-play provenance is certified."}


def chronicle(world: WorldState | None, revision: int, view: str) -> dict[str, Any]:
    """Bounded, presentation-only projection of one committed life.

    The view selects facts, not a new simulation. No implicit recap polling,
    decision, generated portrait, or inferred familial link is performed.
    """
    if view not in ("life", "family", "threads", "finances"):
        raise ValueError("Choose life, family, threads or finances.")
    base = {"format": "aetherweave-chronicle-v1", "view": view,
            "fictional": True, "read_only": True, "revision": revision}
    if world is None:
        return {**base, "revision": 0, "stage": "start"}
    _validate(world, revision)
    person = world.protagonist()
    base.update(_identity(world, revision), stage="saved",
                life_status="alive" if person.death_year is None else "deceased",
                birth_year=person.birth_year, death_year=person.death_year)
    from .personal_contracts import household,union_record
    current=world.relationship_journey
    if current and current.protagonist_id==person.id and union_record(world,current):
        base["household"]=household(world,person.id)
    if view == "family":
        from .life_extensions import pregnancy_records
        records=[r for r in pregnancy_records(world) if person.id in (r["actor_id"],r["partner_id"])]
        if records: base["family_plan_records"]=records[-8:]
        return {**base, "family": living_relationships.family_snapshot(world)}
    if view == "finances":
        f = person.finances
        # Do not silently manufacture exact historical cents for legacy saves.
        if f.money_cents is None:
            return {**base, "financial_basis": "legacy_rounded",
                    "balances": {k: f.cents(k) for k in (
                        "liquid_savings", "annual_income", "real_estate_value",
                        "depreciating_assets", "debt_principal")}}
        return {**base, "financial_basis": "canonical_cents",
                "balances": {k: f.cents(k) for k in (
                    "liquid_savings", "annual_income", "real_estate_value",
                    "depreciating_assets", "debt_principal")},
                "net_worth_cents": f.net_worth_cents}
    if view == "life":
        return base
    actor = person.id
    threads = []
    # A bounded recent window is explicitly labeled. Open promises come
    # from the full ledger, independent of the recent display window.
    for index in range(len(world.event_log) - 1, max(-1, len(world.event_log) - 257), -1):
        event = world.event_log[index]
        if event.origin != living_relationships.ORIGIN or actor not in event.involved:
            continue
        kind = living_relationships._kind(event)
        if kind not in {"promise", *living_relationships.RESOLVED, "apologize", "appreciate"}:
            continue
        threads.append({"event_index": index, "year": event.year,
                        "title": event.title[:120], "kind": kind,
                        "cause_id": event.cause_id})
        if len(threads) == 6:
            break
    result = {**base, "open_commitments": _commitments(world),
              "recent_relationship_events": threads, "recent_window": 256,
              "shared_goal": None, "relationship_journey": None,
              "npc_goals": []}
    goal = world.shared_ambition
    if goal is not None and goal.current_terms.protagonist_id == actor:
        terms = goal.current_terms
        last = goal.measurements[-1] if goal.measurements else None
        result["shared_goal"] = {
            "participant": world.characters[terms.participant_id].name[:120],
            "status": goal.status, "review_year": terms.review_year,
            "deadline_year": terms.deadline_year,
            "target_cents": terms.combined_target_cents,
            "last_measurement": None if last is None else {
                "year": last.year, "event_index": last.event_index,
                "ready_cents": last.protagonist_ready_cents + last.participant_ready_cents},
            "consent_event_indices": [c.event_index for c in goal.terms_history[-1].consents],
        }
    journey = world.relationship_journey
    if journey is not None and journey.protagonist_id == actor:
        from .personal_contracts import stage,union_record
        record=union_record(world,journey)
        result["relationship_journey"] = {
            "participant": world.characters[journey.participant_id].name[:120],
            "status":stage(world,journey), "event_index":record["marriage_event"] if record and record["status"]=="married" else journey.steps[-1].event_index}
        if record:
            result["relationship_journey"]["union"]=record
    from .life_extensions import intentions
    personal=intentions(world,actor)
    if personal: result["personal_life_threads"]=personal
    agency = world.npc_agency
    if agency is not None and agency.observer_id == actor:
        for track in agency.tracks:
            last = track.initiatives[-1] if track.initiatives else None
            result["npc_goals"].append({
                "name": world.characters[track.actor_id].name[:120],
                "kind": track.skill_id or track.kind, "status": track.status,
                "deadline_year": track.deadline_year,
                "event_index": track.activation_event_index if last is None else last.event_index})
    return result


def _prior_personal_payments(before: WorldState, budget) -> dict[str, Any]:
    """One pass over actor-owned steps. Opening cash already reflects both postings."""
    from .personal_contracts import COUNT, COUNT_EFFECTS, COUNT_NET, RULES, history

    result = {}
    indices = []
    for index, event, step in history(before, before.protagonist_id):
        if event.year != before.current_year:
            continue
        if step["kind"] == "course":
            if event.impacts.get("spent_cents") != RULES["course"][2]:
                raise ValueError("Course payment differs from the confirmed step")
            indices.append(index)
        elif step["kind"] == COUNT:
            if COUNT in result or any(event.impacts.get(k) != v for k, v in COUNT_EFFECTS.items()):
                raise ValueError("Ambiguous or incorrect inventory payment")
            annual = None if budget is None else budget["gross_cents"] - budget["tax_cents"]
            result[COUNT] = {
                **COUNT_EFFECTS, "job": COUNT, "step_index": index,
                "actor_id": event.actor_id, "year": event.year,
                "annual_task_residual_cents": 0, "salary_advance_cents": 0,
                "annual_wage_net_cents": annual,
                "combined_net_earnings_cents": None if annual is None else COUNT_NET + annual,
                "note": "Already paid before the annual turn. Opening cash reflects any later spending.",
            }
    if indices:
        result["prior_vocational_fees"] = {
            "paid_cents": len(indices) * RULES["course"][2],
            "step_indices": indices,
            "note": "Paid before this annual turn and reflected in opening cash. Do not subtract again.",
        }
    return result


def _year_finances(before: WorldState, after: WorldState, start: int) -> dict[str, Any]:
    """Separate the annual allocation from changes made by other agents."""
    from .budget_policy import wage_receipt
    from .lifecycle_contract import verify_budget_receipt

    person = before.protagonist()
    opening, closing = person.finances, after.protagonist().finances
    result = {
        "cash_open_cents": opening.cents("liquid_savings"),
        "cash_close_cents": closing.cents("liquid_savings"),
        "debt_open_cents": opening.cents("debt_principal"),
        "debt_close_cents": closing.cents("debt_principal"),
        "opening_annual_wage_cents": person.career.wage_cents(),
        "budget": None,
        "timing": ("A job quote or work shift pays no immediate wages. Annual processing "
                   "uses the occupation then in effect. Intensive study with attendance "
                   "multiplies wages by 70%. No separate tuition charge is modeled."),
    }
    for i in range(start, len(after.event_log)):
        e = after.event_log[i]
        if (e.actor_id != person.id or e.origin != "agent:finances"
                or e.tags not in (["finance", "household_budget_v2"], ["finance", "household_budget_v3"])):
            continue
        verify_budget_receipt(e)
        if result["budget"] is not None or any(not float(v).is_integer() for v in e.impacts.values()):
            raise ValueError("Ambiguous or fractional annual budget evidence.")
        budget = {k: int(v) for k, v in e.impacts.items()}
        result["budget"] = {**budget, "event_index": i, "event_year": e.year}
        payroll = wage_receipt(after, e)
        if payroll is not None:
            result["payroll"] = {**payroll, "budget_event_index": i}
            result["timing"] = (
                "The annual budget includes gross wages once. Work shifts and job offers pay no "
                "immediate wages. Reduced earnings are not a tuition payment. No separate tuition "
                "debit is modeled. Paid vocational courses are separate personal actions."
            )
        for label in ("cash", "debt"):
            result[f"other_{label}_change_cents"] = (
                result[f"{label}_close_cents"] - result[f"{label}_open_cents"]
                - (budget[f"{label}_after_cents"] - budget[f"{label}_before_cents"])
            )
    result.update(_prior_personal_payments(before, result["budget"]))
    if result["budget"] is not None:
        result["scope"] = ("Budget balances bracket only the allocation. Essential costs include "
                           "any dependent and health allowances. Other changes are net differences, "
                           "with no inferred cause.")
    elif after.current_year - person.birth_year < 18:
        result["scope"] = "No personal annual budget was posted for this child. No household payer is recorded."
    else:
        result["scope"] = "No itemized annual budget recorded. Do not infer a payment."
    return result


def year_summary(before: WorldState, after: WorldState, revision: int) -> dict[str, Any]:
    """Report only events appended by this turn, including world history."""
    _validate(after, revision)
    start, end = len(before.event_log), len(after.event_log)
    if (before.protagonist_id != after.protagonist_id or end < start
            or after.current_year != before.current_year + 1):
        raise ValueError("Inconsistent annual summary boundary.")
    stop = min(end, start + 12)
    events = []
    for i in range(start, stop):
        e = after.event_log[i]
        events.append({
            "event_index": i, "event_year": e.year, "title": e.title[:120],
            "origin": e.origin[:120], "description": e.description[:240],
            "description_truncated": len(e.description) > 240,
        })
    from .annual_movements import receipt
    finances = _year_finances(before, after, start)
    movements = receipt(before, after, revision, finances["budget"])
    if movements is not None:
        finances["movements_v1"] = movements
    return {
        "revision": revision, "protagonist_id": after.protagonist_id,
        "from_year": before.current_year, "to_year": after.current_year,
        "event_count": end - start, "events": events,
        "next_cursor": _cursor(after, revision, "journal", stop - 1) if stop < end else None,
        "finances": finances,
        "instruction": ("Report recorded milestones including family and achievements. "
                        "Occurrence during this year alone establishes neither plan causation "
                        "nor player involvement. Read life_journal with next_cursor for more. "
                        "Check individual entries with recorded_event_evidence at this revision."),
    }
