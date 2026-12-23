"""CareerState, Occupation, and basic economy models."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator
from . import money


class Occupation(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    title: str
    sector: Literal["trades", "service", "tech", "finance", "arts", "academia", "healthcare", "entrepreneur", "none"] = "none"
    income: float = 0.0
    income_unit: Literal["usd", "thousands"] | None = None
    income_cents: int | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        out = handler(self)
        if self.income_cents is None:
            out.pop("income_cents", None)
        return out

    @model_validator(mode="after")
    def _valid_wage(self):
        if self.income_cents is not None:
            money.checked(self.income_cents)
            if self.income_unit is None or self.income != self.income_cents / (100000 if self.income_unit == "thousands" else 100):
                raise ValueError("Wage quote mirror mismatch")
        return self

    def __setattr__(self, name, value):
        if name in {"income", "income_unit", "income_cents"} and getattr(self, "income_cents", None) is not None:
            raise ValueError("Use exact wage quote revaluation")
        super().__setattr__(name, value)
    prestige: float = 0.0  # social/professional signal


class CareerEvent(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    year: int
    kind: str  # "hire", "promo", "fire", "pivot", "raise", "failure"
    title: str
    delta_wealth: float = 0.0
    delta_reputation: float = 0.0
    notes: str = ""


class CareerState(BaseModel):
    """Job, performance, human capital, professional reputation."""

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    current_occupation: Optional[Occupation] = None
    history: list[CareerEvent] = Field(default_factory=list)
    human_capital: float = Field(default=35.0, ge=0.0, le=120.0)  # education + broad capability proxy
    performance_score: float = Field(default=0.55, ge=0.0, le=1.0)  # last period normalized
    reputation_professional: float = Field(default=0.0, ge=-1.0, le=1.0)

    def effective_income_unit(self) -> Literal["usd", "thousands"]:
        """Resolve legacy unit from current job's last acquisition record."""
        occupation = self.current_occupation
        if occupation is None:
            return "usd"
        if occupation.income_unit is not None:
            return occupation.income_unit
        for entry in reversed(self.history):
            if entry.kind not in {"hire", "pivot", "fire"}:
                continue
            if (entry.kind != "fire" and entry.title == occupation.title
                    and entry.notes.startswith(("entry-level into ", "pivot from ",
                                               "npc-bg hire into ", "npc-bg pivot to ",
                                               "authored pivot from "))):
                return "thousands"
            break
        return "usd"

    def wage_cents(self) -> int:
        occ = self.current_occupation
        if occ is None:
            return 0
        if occ.income_cents is not None:
            occ._valid_wage()
            return occ.income_cents
        return money.round_cents(money.decimal(occ.income) * (1000 if self.effective_income_unit() == "thousands" else 1))

    def _install_wage(self, cents: int) -> None:
        occ = self.current_occupation
        if occ is None:
            raise ValueError("No occupation")
        unit = self.effective_income_unit()
        # Replace, don't mutate the old quote. Caller holding old references
        # must not write through them after revaluation.
        candidate = Occupation.model_validate({**occ.model_dump(), "income": cents / (100000 if unit == "thousands" else 100),
            "income_unit": unit, "income_cents": money.checked(cents)})
        object.__setattr__(occ, "__dict__", candidate.__dict__)

    def canonicalize_wage(self) -> None:
        if self.current_occupation is not None:
            if self.current_occupation.income_cents is not None:
                self.current_occupation._valid_wage()
                return
            self._install_wage(self.wage_cents())

    def reprice_wage(self, new_quote) -> None:
        if money.historical_replay():
            occ = self.current_occupation
            if occ is None or occ.income_cents is not None:
                raise ValueError("Historical wage repricing requires legacy quote")
            occ.income = new_quote
            return
        old = self.wage_cents()
        target = money.round_cents(money.decimal(new_quote) * (1000 if self.effective_income_unit() == "thousands" else 1))
        self._install_wage(money.post(old, max(0,target-old), max(0,old-target)))

    def apply_performance(self, econ_mood: float, skill_match: float, discipline: float, network: float, rng: float) -> tuple[float, str]:
        """Returns (new_performance, outcome_kind). Pure rules."""
        base = (skill_match * 0.45 + discipline * 0.30 + network * 0.15 + (self.human_capital / 100.0) * 0.10)
        perf = max(0.05, min(0.98, base * (1.0 + econ_mood * 0.25) + (rng - 0.5) * 0.12))
        kind = "flat"
        if perf > 0.82 and self.performance_score > 0.70:
            kind = "promo"
        elif perf < 0.32:
            kind = "struggle"
        self.performance_score = perf
        return perf, kind