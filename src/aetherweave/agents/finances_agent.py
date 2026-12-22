"""FinancesAgent — per-year balance-sheet tick for the protagonist.

Each tick advances the Mincer wage + the financial stocks: liquid
savings compound, real estate appreciates, depreciating assets bleed,
debt accrues at the carried rate, and a bankruptcy gate fires when debt
exceeds 5x annual income with non-positive liquid savings.

Owned slice: none of the inline engine slices touch finances, so this
agent is purely additive — it does not appear in
``engine.owned_slices`` and registers with a unique ``name = "finances"``
so the Director's skip_slices logic can identify it later if needed.

Determinism: every random draw pulls from ``rng_factory("finances")``.
Today the only stochastic input is the real-estate appreciation noise
band; the Mincer wage + debt accrual are pure deterministic functions
of the FinancesState.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.simulation.rules.finance_growth import apply_passive_growth
from aetherweave.simulation.rules.income import tick_finances

# Real-estate appreciation noise band. Centered at zero so the expected
# appreciation matches the income rule default; +/- 1% per year keeps
# the stock from drifting unrealistically while still producing
# year-over-year variation a replay can reproduce.
_REAL_ESTATE_NOISE_LO: float = -0.01
_REAL_ESTATE_NOISE_HI: float = 0.01


class FinancesAgent(AgentBase):
    """Owns the protagonist's per-year balance-sheet advance.

    On tick:
      1. Sync ``finances.education_years`` from
         ``character.education_record.years_attended`` so the Mincer
         wage tracks the EducationAgent's view of schooling.
      2. Call ``tick_finances`` with a category-isolated noise draw and
         replace ``prot.finances`` with the advanced state.
      3. Gate the experience bump on employment: ``tick_finances``
         unconditionally adds +1 to work_experience_years; unemployed
         years should not accrue Mincer experience, so we undo that
         bump when no occupation is held.
      4. If the bankruptcy gate triggered, emit a single
         ``Event(category="career", title="Bankruptcy", ..., origin="agent:finances")`` with a
         ripple horizon of 4 years and a +0.2 stress_load impact.
    """

    name = "finances"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        rng = rng_factory("finances")

        finances = prot.finances
        # Mirror education_years from the EducationAgent's record. Clamp
        # to the FinancesState field bound [0, 25] so an upstream
        # overshoot can't poison the wage tick.
        finances.education_years = float(
            min(25, max(0, prot.education_record.years_attended))
        )
        employed = prot.career.current_occupation is not None
        pre_experience = finances.work_experience_years
        pre_liquid = finances.liquid_savings

        advanced, bankrupt = tick_finances(
            finances,
            real_estate_noise=rng.uniform(_REAL_ESTATE_NOISE_LO, _REAL_ESTATE_NOISE_HI),
        )

        # Unemployed years do not accrue experience. tick_finances added
        # +1 unconditionally; undo that bump when no occupation was held.
        if not employed:
            advanced.work_experience_years = pre_experience

        # WHY: tick_finances bakes a legacy * 1.02 passive bump into the
        # liquid_savings update. We strip it back to principal and apply
        # apply_passive_growth as ONE explicit, documented step scaled
        # by the LifeContext factor — incarceration sets factor=0.0 so
        # assets freeze.
        legacy_growth = pre_liquid * 0.02
        inflow = advanced.liquid_savings - pre_liquid - legacy_growth
        ctx = getattr(world, "_life_context", None)
        factor = 1.0 if ctx is None else ctx.investment_growth_factor
        # The inflow is the wage-savings component (income * savings_rate).
        # When the LifeContext forces income to zero (incarceration), there
        # is no wage and therefore no wage-savings inflow — zero it so
        # liquid_savings genuinely freezes. CoherenceAgent zeroes
        # annual_income later this tick; without this gate the inflow would
        # still slip in and violate the no-passive-growth invariant.
        if ctx is not None and ctx.income_must_be_zero:
            inflow = 0.0
        pre_growth = advanced.model_copy(update={"liquid_savings": pre_liquid})
        grown = apply_passive_growth(pre_growth, growth_factor=factor)
        advanced.liquid_savings = grown.liquid_savings + inflow

        prot.finances = advanced

        events: list[Event] = []
        if bankrupt:
            events.append(Event(
                year=year,
                category="career",
                title="Bankruptcy",
                description=(
                    f"At {year - prot.birth_year}, {prot.name}'s debts "
                    f"outrun their income and savings. The court files "
                    f"the petition; the balance sheet resets to ruin."
                ),
                impacts={"stress_load": 0.2},
                tags=["bankruptcy", "finance"],
                ripple_horizon=4, origin="agent:finances",
            ))
        return events


__all__ = ["FinancesAgent"]
