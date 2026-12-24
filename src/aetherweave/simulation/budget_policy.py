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


@dataclass(frozen=True)
class WageBasis:
    """Transient posting inputs. Never infer them from a later career or a chosen plan."""

    actor: str
    year: int
    wage_cents: int
    employed: bool
    sick_pay: bool
    intensive_attendance: bool

    def reconcile(self, gross: int, tax: int) -> dict[str, int | bool]:
        """Check the existing annual rule with integer arithmetic and one half-even rounding."""
        money.checked(self.wage_cents)
        money.checked(gross)
        money.checked(tax)
        if any(type(flag) is not bool for flag in (self.employed, self.sick_pay, self.intensive_attendance)):
            raise ValueError("Invalid wage factors")
        if not self.employed and (self.wage_cents or self.sick_pay):
            raise ValueError("Wage basis without an occupation")
        sick_percent = 50 if self.sick_pay else 100
        study_percent = 70 if self.employed and self.intensive_attendance else 100
        whole, remainder = divmod(self.wage_cents * sick_percent * study_percent, 10_000)
        expected = whole + int(remainder > 5000 or (remainder == 5000 and whole % 2 == 1))
        if gross != expected or tax != money.ratio(gross, Decimal("0.20")):
            raise ValueError("Annual gross or tax differs from the settlement wage basis")
        return {
            "version": 1,
            "employed": self.employed,
            "settlement_wage_cents": self.wage_cents,
            "sick_pay_percent": sick_percent,
            "intensive_study_attended": self.intensive_attendance,
            "study_pay_percent": study_percent,
            "wage_reduction_cents": self.wage_cents - gross,
            "after_tax_cents": gross - tax,
            "separate_tuition_debit_cents": 0,
        }


def wage_receipt(world, event):
    """Bind only the current tick's evidence to the actual household posting."""
    basis = getattr(world, "_annual_wage_basis", None)
    if basis is None:
        return None
    if (not isinstance(basis, WageBasis) or event.actor_id != world.protagonist_id
            or basis.actor != event.actor_id or basis.year != event.year
            or event.year + 1 != world.current_year or event.origin != "agent:finances"):
        raise ValueError("Annual wage evidence belongs to another settlement")
    # The caller verifies the complete integer-valued budget before conversion.
    return basis.reconcile(int(event.impacts["gross_cents"]), int(event.impacts["tax_cents"]))
