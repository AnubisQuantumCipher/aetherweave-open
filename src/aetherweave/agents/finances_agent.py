"""Deterministic annual household budget.

Earned income requires a real adult occupation. Costs are a simplified
USD-equivalent budget, not a calibrated household-economic model. Children
are supported by guardians; inherited savings are preserved. No assumed
pension or benefit payment is fabricated. Adult shortfalls draw on savings,
then bounded new consumer debt; unmet costs are explicitly recorded.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.models import money
from aetherweave.simulation.annual_movements import mark
from decimal import Decimal
from aetherweave.simulation.rules.finance_growth import apply_passive_growth
from aetherweave.simulation.budget_policy import WageBasis, allocate

_ESSENTIAL_COST = 18_000.0
_INCOME_TAX_RATE = 0.20
_DISCRETIONARY_RATE = 0.70
_CONSUMER_CREDIT_LIMIT = 30_000.0
_MAX_ANNUAL_NEW_DEBT = 12_000.0


class FinancesAgent(AgentBase):
    name = "finances"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        if money.historical_replay():
            return self._tick_historical(world, year, rng_factory)
        prot = world.protagonist()
        ctx = getattr(world, "_life_context", None)
        if world.schema_version >= 2:
            from aetherweave.simulation.life_context import derive_life_context
            ctx = derive_life_context(world)
        age = year - prot.birth_year
        fin = prot.finances.model_copy()
        fin.education_years = float(min(25, max(0, prot.education_record.years_attended)))
        if prot.death_year is not None or (ctx is not None and ctx.status == "incarcerated"):
            pos = len(fin._money_journal)
            fin.set_cents("annual_income", 0)
            mark(world, fin, pos, "income_clear")
            prot.finances = fin
            return []
        occupation = prot.career.current_occupation
        employed = age >= 18 and occupation is not None
        # The occupation record already contains the simulated wage: do
        # not conjure a second wage from schooling, or pay an unemployed person.
        wage = prot.career.wage_cents() if employed else 0
        income = Decimal(wage) / 100
        if employed and ctx is not None and ctx.status == "hospitalized":
            income *= Decimal("0.50")  # bounded sick-pay approximation
        # An intensive chosen study year trades paid hours for learning;
        # only apply to real wages and confirmed attendance.
        if employed and getattr(world, "_adult_study_attended", False):
            income *= Decimal("0.70")
        income_cents = money.round_cents(income)
        pos = len(fin._money_journal)
        fin.set_cents("annual_income", income_cents)
        mark(world, fin, pos, "income_basis")
        if employed:
            fin.work_experience_years = min(70.0, fin.work_experience_years + 1.0)
        factor = 1.0 if ctx is None else ctx.investment_growth_factor
        pos = len(fin._money_journal)
        fin = apply_passive_growth(fin, growth_factor=factor)
        rng = rng_factory("finances")
        fin.set_cents("real_estate_value", money.ratio(fin.cents("real_estate_value"), Decimal("1.03") + money.decimal(rng.uniform(-0.01, 0.01))))
        fin.set_cents("depreciating_assets", money.ratio(fin.cents("depreciating_assets"), Decimal("0.90")))
        fin.set_cents("debt_principal", money.ratio(fin.cents("debt_principal"), 1 + money.decimal(fin.debt_rate)))
        mark(world, fin, pos, "revalue")
        if age < 18:
            prot.finances = fin
            return []
        budgeting = getattr(world, "_annual_focus", "") == "financial_focus" and (
            ctx is None or ctx.status in {"free","unemployed","retired"}
        )
        # Versioned v2 household policy: same fictional essential-cost
        # parameters as the separately modeled participant, no invented
        # dependents, and no retroactive changes to older transactions.
        essential = money.round_cents(_ESSENTIAL_COST)
        dependents = ()
        if world.schema_version >= 2:
            from aetherweave.simulation.participant_budget import (
                _dependents, DEPENDENT_CENTS, HEALTH_CENTS,
            )
            dependents = _dependents(world, prot.id)
            essential += len(dependents) * DEPENDENT_CENTS
            if ctx is not None and ctx.status == "hospitalized":
                essential += HEALTH_CENTS
        cash_before = fin.cents("liquid_savings")
        debt_before = fin.cents("debt_principal")
        from aetherweave.simulation import rental
        step = rental.settlement(world, prot.id, year) if world.schema_version == 2 else None
        prepaid = rental.PRICE if step is not None else 0
        allocation = allocate(
            income_cents, cash_before, debt_before,
            essential_cents=essential, prepaid_cents=prepaid,
            discretionary_rate=0.30 if budgeting else _DISCRETIONARY_RATE,
            tax_rate=_INCOME_TAX_RATE,
        )
        pos = len(fin._money_journal)
        fin.post("debt_principal", debit=allocation.debt_payment_cents)
        fin.post("liquid_savings", credit=allocation.savings_credit_cents)
        fin.post("liquid_savings", debit=allocation.savings_draw_cents)
        unmet = allocation.unmet_cents
        borrowing = 0
        if unmet:
            from aetherweave import authority
            next_debt, borrowing = authority.consumer_borrow(fin.cents("debt_principal"), unmet)
            fin.post("debt_principal", credit=borrowing)
            if fin.cents("debt_principal") != next_debt:
                raise ValueError("Consumer credit posting disagrees with authority")
            unmet -= borrowing
        mark(world, fin, pos, "budget")
        prot.finances = fin
        events: list[Event] = []
        if world.schema_version >= 2:
            basis = WageBasis(prot.id, year, wage, employed,
                              employed and ctx is not None and ctx.status == "hospitalized",
                              getattr(world, "_adult_study_attended", False))
            basis.reconcile(fin.cents("annual_income"), allocation.tax_cents)
            world._annual_wage_basis = basis
            # This is a transaction-stage receipt, not a net-worth promise:
            # ambient investments/other specialist changes are separate.
            if (fin.cents("liquid_savings") != cash_before + allocation.savings_credit_cents - allocation.savings_draw_cents
                    or fin.cents("debt_principal") != debt_before - allocation.debt_payment_cents + borrowing):
                raise ValueError("Household budget postings disagree with allocation")
            events.append(Event(
                year=year, category="world", title="Household budget recorded",
                description=("Modeled annual wages, taxes, essential costs, discretionary costs and consumer credit were allocated using household budget v2."
                             if step is None else f"Budget v3 counted $1,200 already paid for a room at event #{step} toward annual essentials."),
                involved=[prot.id], actor_id=prot.id, origin="agent:finances",
                tags=["finance", "household_budget_v2" if step is None else rental.BUDGET],
                impacts={
                    "cash_before_cents": float(cash_before),
                    "cash_after_cents": float(fin.cents("liquid_savings")),
                    "debt_before_cents": float(debt_before),
                    "debt_after_cents": float(fin.cents("debt_principal")),
                    "gross_cents": float(income_cents),
                    "tax_cents": float(allocation.tax_cents),
                    "essential_cents": float(allocation.essential_cents),
                    **({"prepaid_rent_cents": float(prepaid), "rent_step_index": float(step),
                        "full_essential_cents": float(essential)} if step is not None else {}),
                    "discretionary_cents": float(allocation.discretionary_cents),
                    "dependent_count": float(len(dependents)),
                    "health_cost_cents": float(300000 if ctx is not None and ctx.status == "hospitalized" else 0),
                    "debt_service_cents": float(allocation.debt_payment_cents),
                    "savings_cents": float(allocation.savings_credit_cents),
                    "draw_cents": float(allocation.savings_draw_cents),
                    "borrowing_cents": float(borrowing),
                    "unmet_cents": float(unmet),
                },
            ))
        if unmet > 0:
            events.append(Event(
                year=year, category="chaos", title="Household budget shortfall",
                description=f"After wages, available savings and bounded borrowing, essential costs of ${unmet/100:,.2f} remained unmet.",
                impacts={"stress_load": 0.05},
                tags=["finance", "hardship"], involved=[prot.id],
                origin="agent:finances",
            ))
        # Do not imply a legal court discharge or invent cash: record distress.
        if fin.debt_principal > max(30_000.0, 5.0 * (income_cents/100)) and fin.liquid_savings <= 0:
            events.append(Event(
                year=year, category="chaos", title="Severe debt distress",
                description="Outstanding debt exceeded the household solvency threshold; no debt was automatically forgiven.",
                impacts={"stress_load": 0.08},
                tags=["finance", "debt_distress"], involved=[prot.id],
                origin="agent:finances",
            ))
        return events


    def _tick_historical(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        ctx = getattr(world, "_life_context", None)
        if world.schema_version >= 2:
            from aetherweave.simulation.life_context import derive_life_context
            ctx = derive_life_context(world)
        age = year - prot.birth_year
        fin = prot.finances.model_copy()
        fin.education_years = float(min(25, max(0, prot.education_record.years_attended)))
        if prot.death_year is not None or (ctx is not None and ctx.status == "incarcerated"):
            fin.annual_income = 0.0
            prot.finances = fin
            return []
        occupation = prot.career.current_occupation
        employed = age >= 18 and occupation is not None
        # The occupation record already contains the simulated wage: do
        # not conjure a second wage from schooling, or pay an unemployed person.
        income = max(0.0, occupation.income) if employed else 0.0
        if employed and prot.career.effective_income_unit() == "thousands":
            income *= 1000.0
        if employed and ctx is not None and ctx.status == "hospitalized":
            income *= 0.50  # bounded sick-pay approximation
        # An intensive chosen study year trades paid hours for learning;
        # only apply to real wages and confirmed attendance.
        if employed and getattr(world, "_adult_study_attended", False):
            income *= 0.70
        fin.annual_income = income
        if employed:
            fin.work_experience_years = min(70.0, fin.work_experience_years + 1.0)
        factor = 1.0 if ctx is None else ctx.investment_growth_factor
        fin = apply_passive_growth(fin, growth_factor=factor)
        rng = rng_factory("finances")
        fin.real_estate_value *= 1.03 + rng.uniform(-0.01, 0.01)
        fin.depreciating_assets *= 0.90
        fin.debt_principal *= 1.0 + fin.debt_rate
        if age < 18:
            prot.finances = fin
            return []
        after_tax = income * (1.0 - _INCOME_TAX_RATE)
        # Discretionary spending rises only when essentials are covered.
        budgeting = getattr(world, "_annual_focus", "") == "financial_focus" and (
            ctx is None or ctx.status in {"free","unemployed","retired"}
        )
        discretionary_rate = 0.30 if budgeting else _DISCRETIONARY_RATE
        costs = _ESSENTIAL_COST + max(0.0, after_tax - _ESSENTIAL_COST) * discretionary_rate
        surplus = after_tax - costs
        if surplus >= 0:
            # Pay down outstanding consumer debt before accumulating new cash.
            debt_payment = min(fin.debt_principal, surplus)
            fin.debt_principal -= debt_payment
            fin.liquid_savings += surplus - debt_payment
            unmet = 0.0
        else:
            draw = min(max(0.0, fin.liquid_savings), -surplus)
            fin.liquid_savings -= draw
            deficit = -surplus - draw
            borrowing = min(deficit, _MAX_ANNUAL_NEW_DEBT,
                            max(0.0, _CONSUMER_CREDIT_LIMIT - fin.debt_principal))
            fin.debt_principal += borrowing
            unmet = deficit - borrowing
        prot.finances = fin
        events: list[Event] = []
        if unmet > 0.01:
            events.append(Event(
                year=year, category="chaos", title="Household budget shortfall",
                description=f"After wages, available savings and bounded borrowing, essential costs of ${unmet:,.0f} remained unmet.",
                impacts={"stress_load": 0.05},
                tags=["finance", "hardship"], involved=[prot.id],
                origin="agent:finances",
            ))
        # Do not imply a legal court discharge or invent cash: record distress.
        if fin.debt_principal > max(30_000.0, 5.0 * income) and fin.liquid_savings <= 0:
            events.append(Event(
                year=year, category="chaos", title="Severe debt distress",
                description="Outstanding debt exceeded the household solvency threshold; no debt was automatically forgiven.",
                impacts={"stress_load": 0.08},
                tags=["finance", "debt_distress"], involved=[prot.id],
                origin="agent:finances",
            ))
        return events


__all__ = ["FinancesAgent"]
