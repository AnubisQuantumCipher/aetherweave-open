"""FinancesState — personal balance sheet and labour-market endowment.

A small persistent record of the protagonist's economic position. Income
is *not* stored here — it is recomputed each tick from education and
work experience via the Mincer earnings function in
``simulation.rules.income``. The fields here are the durable stocks
(assets, debt) and the human-capital scalars that feed the wage model.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class FinancesState(BaseModel):
    """Stocks, debts, and Mincer inputs.

    All monetary fields are in nominal currency units (USD-equivalent).
    ``annual_income`` is the most recent realized wage from the Mincer
    tick; downstream agents read it instead of recomputing.
    """

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    liquid_savings: float = Field(default=0.0)
    real_estate_value: float = Field(default=0.0, ge=0.0)
    depreciating_assets: float = Field(default=0.0, ge=0.0)
    debt_principal: float = Field(default=0.0, ge=0.0)
    debt_rate: float = Field(default=0.05, ge=0.0, le=1.0)
    education_years: float = Field(default=12.0, ge=0.0, le=25.0)
    work_experience_years: float = Field(default=0.0, ge=0.0, le=70.0)
    annual_income: float = Field(default=0.0, ge=0.0)

    @property
    def net_worth(self) -> float:
        return (
            self.liquid_savings
            + self.real_estate_value
            + self.depreciating_assets
            - self.debt_principal
        )


__all__ = ["FinancesState"]
