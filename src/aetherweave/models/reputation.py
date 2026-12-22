"""ReputationVector — five-axis social standing.

A small persistent record of how the protagonist is perceived across
distinct social domains. Each axis is independent — a brilliant
professional reputation does not automatically buy social warmth, and a
clean legal record does not imply fulfillment.

Updated by ConsequenceAgent based on event categories/tags. Values are
intentionally bounded tight so a single dramatic event nudges, but does
not dominate; reputation accrues over a lifetime.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ReputationVector(BaseModel):
    """Five-axis reputation, each in [-1.0, 1.0].

    - legal: lawful standing (warrants, charges, settlements push negative).
    - social: warmth, popularity, perceived trustworthiness among peers.
    - professional: peer/industry esteem; mirrors career.reputation_professional
      but accumulates from broader event signals (not only career events).
    - fulfillment: subjective life-satisfaction signal — drives goal/values
      drift indirectly via downstream agents.
    - criminal_record: irreversible-leaning record marker. Only crime/legal
      tagged events should push this negative; recovery is slow.
    """

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    legal: float = Field(default=0.0, ge=-1.0, le=1.0)
    social: float = Field(default=0.0, ge=-1.0, le=1.0)
    professional: float = Field(default=0.0, ge=-1.0, le=1.0)
    fulfillment: float = Field(default=0.0, ge=-1.0, le=1.0)
    criminal_record: float = Field(default=0.0, ge=-1.0, le=1.0)


__all__ = ["ReputationVector"]
