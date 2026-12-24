"""Pure exact-cent household allocation, shared by player and NPC budgets.

Figures are fictional USD-equivalent policy parameters, not real household
bills or proof of disposable income. The allocation has no authority to borrow
or move money; the caller must post the checked results.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from aetherweave.models import money


@dataclass(frozen=True)
class Allocation:
    gross_cents: int
    tax_cents: int
    after_tax_cents: int
    essential_cents: int
    discretionary_cents: int
    debt_payment_cents: int
    savings_credit_cents: int
    savings_draw_cents: int
    unmet_cents: int


def allocate(
    income_cents: int, liquid_cents: int, debt_cents: int, *,
    essential_cents: int, discretionary_rate: Decimal | float,
    prepaid_cents: int = 0,
    tax_rate: Decimal | float = Decimal("0.20"),
) -> Allocation:
    """Pay necessary costs then modeled discretionary, then service debt.

    An uncovered deficit draws existing savings, never invents borrowing.
    Caller may independently apply an explicitly authorized credit policy.
    """
    for value in (income_cents, liquid_cents, debt_cents, essential_cents):
        money.checked(value)
    tax = money.decimal(tax_rate)
    disc = money.decimal(discretionary_rate)
    if not 0 <= tax <= 1 or not 0 <= disc <= 1:
        raise ValueError("Budget rates outside 0..1")
    tax_cents = money.ratio(income_cents, tax)
    after_tax = income_cents - tax_cents
    discretionary = money.ratio(max(0, after_tax-essential_cents), disc)
    # Reserve discretionary spending against full need, including already paid housing.
    money.checked(prepaid_cents)
    if prepaid_cents > essential_cents:
        raise ValueError("Prepayment exceeds essential costs")
    essential_cents -= prepaid_cents
    surplus = after_tax - essential_cents - discretionary
    if surplus >= 0:
        payment = min(debt_cents, surplus)
        saving, draw, unmet = surplus-payment, 0, 0
    else:
        draw = min(liquid_cents, -surplus)
        payment, saving, unmet = 0, 0, -surplus-draw
    return Allocation(income_cents, tax_cents, after_tax, essential_cents,
                      discretionary, payment, saving, draw, unmet)
