"""Local room v1. Only validated everyday evidence establishes a paid reservation."""

from __future__ import annotations

from dataclasses import dataclass

RENT = "rent_room_v1"
EXIT = "leave_room_v1"
KINDS = frozenset((RENT, EXIT))
PRICE = 120_000
BUDGET = "household_budget_v3"
TERMS = (
    "Private room for the rest of this game year, even on the last day. "
    "$1,200 upfront counts toward this year's essentials. No deposit or automatic renewal. "
    "Exit is free. No refund or second booking this year. Book again next year to renew."
)


@dataclass(frozen=True)
class Reservation:
    year: int
    location: str
    index: int
    occupied: bool = True


def transition(previous, kind, location, year, index, home):
    if kind == RENT:
        if home or (previous and previous.year >= year):
            raise ValueError("An occupied studio or an existing booking prevents this rental.")
        return Reservation(year, location, index)
    if (
        kind != EXIT
        or not previous
        or not previous.occupied
        or previous.year != year
        or previous.location != location
    ):
        raise ValueError("Choose the currently rented room to leave.")
    return Reservation(year, location, previous.index, False)


def current(ledger, year):
    row = ledger.reservation
    return row if row and row.year == year else None


def terms(world, ledger):
    person = world.characters[ledger.actor]
    row = current(ledger, world.current_year)
    active = bool(row and row.occupied and person.death_year is None)
    return {
        "version": 1,
        "terms": TERMS,
        "year": world.current_year,
        "location_id": row.location if row else person.location_id,
        "occupied": active,
        "paid_cents": PRICE if row else 0,
        "step_index": row.index if row else None,
    }


def settlement(world, actor, year):
    from .personal_contracts import history

    index = None
    for i, event, step in history(world, actor):
        if event.year != year or step["kind"] != RENT:
            continue
        if index is not None or event.impacts.get("spent_cents") != PRICE:
            raise ValueError("Invalid rent payment evidence.")
        index = i
    return index


def check_link(event, index):
    if index is None:
        if BUDGET in event.tags or "prepaid_rent_cents" in event.impacts:
            raise ValueError("Annual rent offset lacks a settled reservation.")
    elif (
        event.tags != ["finance", BUDGET]
        or event.impacts.get("rent_step_index") != index
        or event.impacts.get("prepaid_rent_cents") != PRICE
    ):
        raise ValueError("Annual rent offset differs from the paid reservation.")


def validate_links(world, rows):
    """Reconcile each posted rent adjustment with exactly one earlier paid step."""
    import json

    from .lifecycle_contract import verify_budget_receipt

    paid = {}
    for i, event in rows:
        if event.tags[:2] != ["everyday_agency", "step"] or len(event.tags) != 5:
            continue
        step = json.loads(event.tags[4])
        if not isinstance(step, dict) or step.get("kind") != RENT:
            continue
        key = (event.actor_id, event.year)
        if key in paid or event.impacts.get("spent_cents") != PRICE:
            raise ValueError("Duplicate or invalid rental payment.")
        paid[key] = i

    seen = set()
    for i, event in enumerate(world.event_log):
        key = (event.actor_id, event.year)
        linked = BUDGET in event.tags or "prepaid_rent_cents" in event.impacts
        if not linked and not (key in paid and "household_budget_v2" in event.tags):
            continue
        index = paid.get(key)
        if (
            index is None
            or index >= i
            or key in seen
            or event.origin != "agent:finances"
            or event.involved != [event.actor_id]
            or event.year >= world.current_year
        ):
            raise ValueError("Misattributed or duplicate rental settlement.")
        check_link(event, index)
        verify_budget_receipt(event)
        seen.add(key)


def receipt(before, after, ledger, cost):
    opening = before.protagonist().finances.cents("liquid_savings")
    closing = after.protagonist().finances.cents("liquid_savings")
    room = terms(after, ledger)
    if (
        opening - closing != cost
        or room["paid_cents"] != PRICE
        or cost != (PRICE if room["occupied"] else 0)
    ):
        raise ValueError("Rental posting differs from confirmed occupancy.")
    return {**room, "cash_before_cents": opening, "cash_after_cents": closing}
