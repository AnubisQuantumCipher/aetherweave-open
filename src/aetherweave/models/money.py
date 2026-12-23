"""Exact money boundary. USD-equivalent integer cents, 0..10^12.
Decimal(str(value)) and round-half-even are used ONLY at external rule or
legacy conversion boundaries. Integer cents are passed to the authority.
"""
from __future__ import annotations

from contextvars import ContextVar
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from typing import Any

_historical_replay = ContextVar("historical_money_replay", default=False)


def historical_replay() -> bool:
    return _historical_replay.get()


MAX_CENTS = 10**12
FIELDS = ("liquid_savings", "real_estate_value", "depreciating_assets", "debt_principal", "annual_income")


def checked(value: int) -> int:
    if type(value) is not int or not 0 <= value <= MAX_CENTS:
        raise ValueError("Money cents outside authority domain")
    return value


def decimal(value: Any) -> Decimal:
    if type(value) not in (int, float, Decimal):
        raise ValueError("Money requires numeric input")
    try:
        d = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid numeric money input") from exc
    if not d.is_finite():
        raise ValueError("Nonfinite money input")
    return d


def round_cents(value: Any) -> int:
    """Input is USD-equivalent money; negative values refuse."""
    d = decimal(value)
    if d < 0 or d * 100 > MAX_CENTS:
        raise ValueError("Money outside authority domain")
    return checked(int((d * 100).to_integral_value(rounding=ROUND_HALF_EVEN)))


def ratio(cents: int, factor: Any) -> int:
    checked(cents)
    d = decimal(factor)
    if d < 0:
        raise ValueError("Negative factor")
    return checked(int((Decimal(cents) * d).to_integral_value(rounding=ROUND_HALF_EVEN)))


def post(old: int, credit: int = 0, debit: int = 0) -> int:
    from aetherweave import authority
    return checked(authority.money_post(checked(old), checked(credit), checked(debit)))


def pair(old_donor: int, old_recipient: int, amount: int) -> tuple[int, int]:
    from aetherweave import authority
    a, b = authority.money_transfer(checked(old_donor), checked(old_recipient), checked(amount))
    checked(a); checked(b)
    if a+b != old_donor+old_recipient:
        raise ValueError("Authority conservation mismatch")
    return a, b


def verify_transition(before, after) -> None:
    """Replay staged postings and require exact final canonical money.
    Journal is private transient evidence; nested staged commits carry
    their verified prefix until the persistence boundary serializes state.
    """
    from collections import Counter
    from aetherweave.models.finances import FinancesState
    donors, recipients = Counter(), Counter()
    old_chars = {} if before is None else before.characters
    if set(old_chars) - set(after.characters):
        raise ValueError("Financial account removed")
    for cid, char in after.characters.items():
        old = old_chars[cid].finances if cid in old_chars else FinancesState()
        new = char.finances
        # Preserve untouched historical raw balances verbatim, including
        # subcent values that have not yet crossed the migration boundary.
        # A changed raw balance with no canonical journal always refuses.
        if new.money_cents is None:
            if (old.money_cents is not None or new._money_journal or
                any(getattr(old,k) != getattr(new,k) for k in FIELDS)):
                raise ValueError("Unposted legacy monetary state mutation")
            continue
        expected = old._cent_map()
        prefix = old._money_journal
        if new._money_journal[:len(prefix)] != prefix:
            raise ValueError("Financial journal prefix mismatch")
        for rec in new._money_journal[len(prefix):]:
            kind, field, *args = rec
            if field not in FIELDS:
                raise ValueError("Unknown monetary journal field")
            if kind == "post":
                previous, credit, debit, target = args
                if expected[field] != previous or post(previous, credit, debit) != target:
                    raise ValueError("Financial posting replay mismatch")
                expected[field] = target
            elif kind in ("donor", "recipient"):
                donor_id, recipient_id, donor_field, a, b, amount, x, y = args
                if (donor_id not in after.characters or recipient_id not in after.characters
                    or donor_id == recipient_id or donor_field not in FIELDS
                    or (kind == "donor" and (cid != donor_id or field != donor_field))
                    or (kind == "recipient" and (cid != recipient_id or field != "liquid_savings"))):
                    raise ValueError("Transfer account binding mismatch")
                if pair(a, b, amount) != (x, y):
                    raise ValueError("Transfer replay mismatch")
                previous, target = (a, x) if kind == "donor" else (b, y)
                if expected[field] != previous:
                    raise ValueError("Transfer source mismatch")
                expected[field] = target
                (donors if kind == "donor" else recipients)[tuple(args)] += 1
            else:
                raise ValueError("Unknown journal operation")
        if new.money_cents is None or new._cent_map() != expected:
            raise ValueError("Unposted monetary state mutation")
    if donors != recipients:
        raise ValueError("Unpaired transfer receipt")
    verify_snapshot(after, canonical=False)


def verify_snapshot(world, *, canonical: bool = True) -> None:
    """Read-side validation; never mutate history or persisted financial bytes."""
    for char in world.characters.values():
        if canonical and char.finances.money_cents is None:
            raise ValueError("Canonical balances missing")
        # Validate the legacy conversion domain without changing bytes.
        char.finances._cent_map()
        occ = char.career.current_occupation
        if occ is not None:
            if canonical and occ.income_cents is None:
                raise ValueError("Canonical wage missing")
            char.career.wage_cents()


def migrate_world(world) -> None:
    """Call only on detached candidate. Refuse malformed legacy first."""
    for char in world.characters.values():
        char.finances._cent_map()
        char.career.wage_cents()
    for char in world.characters.values():
        char.finances.canonicalize()
        char.career.canonicalize_wage()
    verify_snapshot(world, canonical=True)

