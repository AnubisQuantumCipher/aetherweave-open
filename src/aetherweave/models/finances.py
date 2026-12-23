"""FinancesState — personal balance sheet and labour-market endowment.

A small persistent record of the protagonist's economic position. Income
is *not* stored here — it is recomputed each tick from education and
work experience via the Mincer earnings function in
``simulation.rules.income``. The fields here are the durable stocks
(assets, debt) and the human-capital scalars that feed the wage model.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_serializer, model_validator
from . import money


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

    money_cents: dict[str, int] | None = None
    _money_journal: list[tuple] = PrivateAttr(default_factory=list)

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        out = handler(self)
        if self.money_cents is None:
            out.pop("money_cents", None)
        return out

    @model_validator(mode="after")
    def _validate_money(self):
        if self.money_cents is not None:
            if set(self.money_cents) != set(money.FIELDS):
                raise ValueError("Incomplete canonical money state")
            for field, cents in self.money_cents.items():
                money.checked(cents)
                if getattr(self, field) != cents / 100:
                    raise ValueError("Canonical money mirror mismatch")
        return self

    def __setattr__(self, name, value):
        if name in (*money.FIELDS, "money_cents") and getattr(self, "money_cents", None) is not None:
            raise ValueError("Use exact money posting API for canonical balances")
        super().__setattr__(name, value)

    def cents(self, name: str) -> int:
        if name not in money.FIELDS:
            raise ValueError("Unknown money field")
        if self.money_cents is None:
            return money.round_cents(getattr(self, name))
        self._validate_money()
        return self.money_cents[name]

    def _cent_map(self) -> dict[str, int]:
        if self.money_cents is not None:
            self._validate_money()
            return dict(self.money_cents)
        return {name: money.round_cents(getattr(self, name)) for name in money.FIELDS}

    def _install_cents(self, values: dict[str, int]) -> None:
        candidate = type(self).model_validate({**self.model_dump(), **{k: v / 100 for k,v in values.items()}, "money_cents": values})
        object.__setattr__(self, "__dict__", candidate.__dict__)
        object.__setattr__(self, "__pydantic_fields_set__", candidate.__pydantic_fields_set__)

    def canonicalize(self) -> None:
        if self.money_cents is not None:
            self._validate_money()
            return
        self._install_cents(self._cent_map())

    def post(self, name: str, *, credit: int = 0, debit: int = 0) -> None:
        values = self._cent_map()
        old = values[name]
        values[name] = money.post(old, credit, debit)
        if self.money_cents is not None and credit == 0 and debit == 0:
            return
        self._install_cents(values)
        self._money_journal.append(("post", name, old, credit, debit, values[name]))

    def set_cents(self, name: str, target: int) -> None:
        if money.historical_replay():
            if name != "annual_income" or target != 0 or self.money_cents is not None:
                raise ValueError("Historical replay only supports income clearing at this boundary")
            self.annual_income = 0.0
            return
        current = self.cents(name)
        money.checked(target)
        self.post(name, credit=max(0,target-current), debit=max(0,current-target))

    def transfer_to(self, other: "FinancesState", amount: int, *, field: str = "liquid_savings", donor_id: str | None = None, recipient_id: str | None = None) -> None:
        if self is other:
            raise ValueError("Self transfer")
        donor, recipient = self._cent_map(), other._cent_map()
        donor_old, recipient_old = donor[field], recipient["liquid_savings"]
        donor[field], recipient["liquid_savings"] = money.pair(donor_old, recipient_old, amount)
        self._install_cents(donor)
        other._install_cents(recipient)
        shared = (donor_id, recipient_id, field, donor_old, recipient_old, amount, donor[field], recipient["liquid_savings"])
        self._money_journal.append(("donor", field, *shared))
        other._money_journal.append(("recipient", "liquid_savings", *shared))

    @property
    def net_worth_cents(self) -> int:
        return self.cents("liquid_savings") + self.cents("real_estate_value") + self.cents("depreciating_assets") - self.cents("debt_principal")

    @property
    def net_worth(self) -> float:
        if self.money_cents is not None:
            return self.net_worth_cents / 100
        return (
            self.liquid_savings
            + self.real_estate_value
            + self.depreciating_assets
            - self.debt_principal
        )


__all__ = ["FinancesState"]
