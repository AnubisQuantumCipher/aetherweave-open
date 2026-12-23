"""Bounded explicit consensual relationship journey records (no wedding)."""
from __future__ import annotations
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Digest=Annotated[str,Field(pattern=r"^[0-9a-f]{64}$")]
Person=Annotated[str,Field(min_length=1,max_length=128)]
Index=Annotated[int,Field(ge=0,lt=20_000)]
Year=Annotated[int,Field(ge=1800,le=5000)]
Status=Literal["dating","committed","declined","withdrawn","impossible","ended"]
TERMINAL=frozenset({"declined","withdrawn","impossible","ended"})


class JourneyStep(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid",frozen=True)
    action: Literal["invite_date","commit_relationship","withdraw","npc_end","close_impossible"]
    response: Literal["accept","decline","withdraw","end","impossible"]
    reason: str=Field(min_length=1,max_length=64,pattern=r"^[a-z_]+$")
    year: Year
    evidence_index: Index
    proposal_event_index: Index | None=None
    event_index: Index
    offer_digest: Digest

    @model_validator(mode="after")
    def valid_step(self):
        if self.action in {"invite_date","commit_relationship"}:
            if self.response not in {"accept","decline"} or self.proposal_event_index is None or not self.evidence_index<self.proposal_event_index<self.event_index:
                raise ValueError("Invitation lacks exact preceding evidence and response")
        elif self.proposal_event_index is not None or self.response != {"withdraw":"withdraw","npc_end":"end","close_impossible":"impossible"}.get(self.action) or not self.evidence_index<self.event_index:
            raise ValueError("Invalid relationship closure")
        expected={"accept":{"recorded_readiness"},"decline":{"not_ready","different_priorities"},"withdraw":{"player_choice"},"end":{"recorded_broken_commitment"},"impossible":{"life_ended_or_succeeded"}}
        if self.reason not in expected[self.response]:raise ValueError("Invalid journey response reason")
        return self


class RelationshipJourney(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid",frozen=True)
    version: Literal[1]=1
    journey_id: Digest
    protagonist_id: Person
    participant_id: Person
    start_year: Year
    status: Status
    steps: list[JourneyStep]=Field(min_length=1,max_length=3)

    @field_validator("version",mode="before")
    @classmethod
    def strict_version(cls,v):
        if type(v) is not int or v!=1:raise ValueError("Unsupported journey version")
        return v

    @model_validator(mode="after")
    def valid_history(self):
        if self.protagonist_id==self.participant_id or self.steps[0].action!="invite_date" or self.steps[0].year!=self.start_year:
            raise ValueError("Journey needs distinct participants and initial invitation")
        status="dating" if self.steps[0].response=="accept" else "declined"
        prior=self.steps[0];committed_attempted=False
        for step in self.steps[1:]:
            if status in TERMINAL or step.year<prior.year or step.event_index<=prior.event_index:
                raise ValueError("Terminal or out-of-order journey transition")
            if step.action=="commit_relationship":
                if status!="dating" or committed_attempted or step.year<=self.start_year or step.evidence_index<=self.steps[0].event_index:
                    raise ValueError("Commitment requires later independent contact evidence")
                committed_attempted=True
                status="committed" if step.response=="accept" else "dating"
            elif step.action in {"withdraw","npc_end","close_impossible"}:
                status={"withdraw":"withdrawn","npc_end":"ended","close_impossible":"impossible"}[step.action]
            else:raise ValueError("Only one invitation per journey")
            prior=step
        if self.status!=status:raise ValueError("Journey status disagrees with history")
        return self

    def digest(self)->str:
        import json,hashlib
        return hashlib.sha256(json.dumps(self.model_dump(),sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
