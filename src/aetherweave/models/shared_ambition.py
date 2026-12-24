"""Bounded, versioned home-readiness agreement records; no money ownership."""
from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator, model_serializer

MAX_CENTS = 10**12
MAX_TERMS = 16
MAX_SETTLEMENTS = 5
Cents = Annotated[int, Field(ge=0, le=MAX_CENTS)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
PersonID = Annotated[str, Field(min_length=1, max_length=128)]
Year = Annotated[int, Field(ge=-10000, le=10000)]
Index = Annotated[int, Field(ge=0, lt=20000)]
Guardrail = Literal["", "protect_stress", "protect_savings"]
Status = Literal["proposed", "countered", "active", "declined", "withdrawn", "achieved", "expired", "impossible"]
TERMINAL = frozenset({"declined", "withdrawn", "achieved", "expired", "impossible"})


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Terms(Record):
    goal_id: Digest
    kind: Literal["home_readiness"] = "home_readiness"
    policy_version: Literal[1] = 1
    version: int = Field(ge=1, le=MAX_TERMS)
    protagonist_id: PersonID
    participant_id: PersonID
    start_year: Year
    review_year: Year
    deadline_year: Year
    protagonist_target_cents: Cents
    participant_target_cents: Cents
    protagonist_reserve_cents: Cents
    participant_reserve_cents: Cents
    combined_target_cents: Cents
    debt_rule: Literal["both_zero"] = "both_zero"
    guardrail: Guardrail = ""

    @model_serializer(mode="wrap")
    def serialize(self, handler):
        value = handler(self)
        if not self.guardrail:
            value.pop("guardrail", None)
        return value


    @field_validator("policy_version", mode="before")
    @classmethod
    def strict_policy(cls, v):
        if type(v) is not int or v != 1: raise ValueError("Unsupported goal policy")
        return v

    @model_validator(mode="after")
    def valid_terms(self):
        if self.protagonist_id == self.participant_id:
            raise ValueError("Shared goal requires distinct participants")
        if not self.start_year < self.review_year <= self.deadline_year <= self.start_year + 5:
            raise ValueError("Goal timeline must fit five years")
        if not self.protagonist_target_cents or not self.participant_target_cents:
            raise ValueError("Both individually owned targets must be positive")
        if self.combined_target_cents != self.protagonist_target_cents + self.participant_target_cents:
            raise ValueError("Combined target must equal individual targets")
        if (self.protagonist_reserve_cents + self.protagonist_target_cents > MAX_CENTS or
                self.participant_reserve_cents + self.participant_target_cents > MAX_CENTS):
            raise ValueError("Reserve and target exceed account capacity")
        return self

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.model_dump(), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


class Consent(Record):
    actor_id: PersonID
    digest: Digest
    decision: Literal["accept", "counter", "decline"]
    reason: str = Field(min_length=1, max_length=64)
    event_index: Index


class TermRecord(Record):
    terms: Terms
    proposal_event_index: Index
    contact_event_index: Index
    consents: list[Consent] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def valid_consents(self):
        ids = {self.terms.protagonist_id, self.terms.participant_id}
        actors = [c.actor_id for c in self.consents]
        if len(set(actors)) != len(actors) or not set(actors) <= ids:
            raise ValueError("Invalid consent actors")
        if any(c.actor_id == self.terms.protagonist_id and c.decision != "accept" for c in self.consents):
            raise ValueError("Player consent cannot substitute NPC response")
        if any(c.digest != self.terms.digest() for c in self.consents):
            raise ValueError("Consent does not bind exact terms")
        return self

    def both_accepted(self) -> bool:
        return len(self.consents) == 2 and all(c.decision == "accept" for c in self.consents)


class Measurement(Record):
    year: Year
    terms_digest: Digest
    protagonist_liquid_cents: Cents
    participant_liquid_cents: Cents
    protagonist_debt_cents: Cents
    participant_debt_cents: Cents
    protagonist_ready_cents: Cents
    participant_ready_cents: Cents
    budget_event_index: Index
    event_index: Index
    achieved: bool


class SharedAmbition(Record):
    schema_version: Literal[1] = 1
    status: Status
    terms_history: list[TermRecord] = Field(min_length=1, max_length=MAX_TERMS)
    measurements: list[Measurement] = Field(default_factory=list, max_length=MAX_SETTLEMENTS)
    closed_event_index: Index | None = None

    @property
    def current_terms(self) -> Terms:
        return self.terms_history[-1].terms

    @property
    def last_budget_year(self) -> int | None:
        return self.measurements[-1].year if self.measurements else None

    @field_validator("schema_version", mode="before")
    @classmethod
    def strict_schema(cls, v):
        if type(v) is not int or v != 1: raise ValueError("Unsupported goal schema")
        return v

    @model_validator(mode="after")
    def valid_agreement(self):
        first = self.terms_history[0].terms
        for i, r in enumerate(self.terms_history, 1):
            t = r.terms
            if t.version != i or (t.goal_id, t.protagonist_id, t.participant_id, t.start_year) != (first.goal_id, first.protagonist_id, first.participant_id, first.start_year):
                raise ValueError("Term history must retain identity and sequential versions")
        current = self.terms_history[-1]
        if self.status == "proposed":
            raise ValueError("Uncommitted proposal cannot be persisted")
        if self.status in {"active", "achieved"} and not current.both_accepted():
            raise ValueError("Agreement requires both exact acceptances")
        if self.status == "countered" and not (len(current.consents) == 1 and current.consents[0].actor_id == current.terms.participant_id and current.consents[0].decision == "accept"):
            raise ValueError("Counter must contain NPC acceptance only")
        if self.status == "declined" and not any(c.actor_id == current.terms.participant_id and c.decision == "decline" for c in current.consents):
            raise ValueError("Decline requires participant refusal")
        if (self.status in TERMINAL) != (self.closed_event_index is not None):
            raise ValueError("Terminal goal closure evidence mismatch")
        years = [m.year for m in self.measurements]
        if years != sorted(set(years)) or any(y < first.start_year or y > first.start_year + 5 for y in years):
            raise ValueError("Annual settlement history is invalid")
        by_digest = {r.terms.digest(): r.terms for r in self.terms_history if r.both_accepted()}
        for m in self.measurements:
            t = by_digest.get(m.terms_digest)
            if t is None:
                raise ValueError("Settlement lacks mutual consent")
            p = min(t.protagonist_target_cents, max(0, m.protagonist_liquid_cents - t.protagonist_reserve_cents))
            n = min(t.participant_target_cents, max(0, m.participant_liquid_cents - t.participant_reserve_cents))
            if (p, n) != (m.protagonist_ready_cents, m.participant_ready_cents) or m.achieved != (p + n == t.combined_target_cents and m.protagonist_debt_cents == m.participant_debt_cents == 0):
                raise ValueError("Settlement does not match actual recorded balance measurement")
        if any(m.achieved for m in self.measurements[:-1]):
            raise ValueError("Terminal achievement cannot have subsequent measurements")
        if (self.status == "achieved") != bool(self.measurements and self.measurements[-1].achieved):
            raise ValueError("Achievement must match settlement")
        return self
