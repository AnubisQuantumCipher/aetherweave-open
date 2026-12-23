"""Bounded, opt-in between-turn fictional life journal.

A revision-authorized host supplies UTC seconds. These are catch-up records,
not evidence that a process was continuously running. No annual state is
mutated, no reward is accrued, and no absence incurs a penalty.
"""
from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aetherweave.models import WorldState
from aetherweave.simulation.life_context import derive_life_context

INTERVAL = 4 * 3600
MAX_CATCHUP = 4
MAX_RECORDS = 32
MAX_CLOCK = 4_102_444_800  # 2100-01-01 UTC, bounded representation
Kind = Literal["rest", "reflection", "work_notes", "study_notes", "hobby", "contact_note"]
Mode = Literal["enable", "pause", "collect"]


class Moment(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    seq: int = Field(ge=1, le=1_000_000)
    year: int = Field(ge=1800, le=5000)
    actor_id: str = Field(min_length=1, max_length=200)
    kind: Kind
    text: str = Field(min_length=1, max_length=400)


class AmbientState(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    enabled: bool
    seed: int = Field(ge=0, le=999999)
    actor_id: str = Field(min_length=1, max_length=200)
    year: int = Field(ge=1800, le=5000)
    clock: int = Field(ge=0, le=MAX_CLOCK)
    seq: int = Field(ge=0, le=1_000_000)
    skipped: int = Field(ge=0, le=MAX_CLOCK)
    records: tuple[Moment, ...] = Field(default=(), max_length=MAX_RECORDS)

    @model_validator(mode="after")
    def coherent(self):
        if self.records:
            expected = tuple(range(self.seq - len(self.records) + 1, self.seq + 1))
            if tuple(m.seq for m in self.records) != expected:
                raise ValueError("Ambient sequence mismatch")
        elif self.seq:
            raise ValueError("Ambient sequence without journal")
        return self


def _clock(value: int) -> int:
    if type(value) is not int or not 0 <= value <= MAX_CLOCK:
        raise ValueError("Invalid authoritative clock")
    return value


def _moment(world: WorldState, seq: int) -> Moment:
    person = world.protagonist()
    candidates: list[tuple[Kind, str]] = [
        ("rest", "Took a quiet break."),
        ("reflection", "Spent a moment reflecting on the future."),
    ]
    status = derive_life_context(world).status
    if status not in {"incarcerated", "hospitalized", "deceased"}:
        if getattr(person.career, "occupation", None):
            candidates.append(("work_notes", "Reviewed work notes and considered the next steps."))
        if world.current_year - person.birth_year < 25:
            candidates.append(("study_notes", "Looked over learning notes without earning a qualification."))
        if person.hobbies:
            candidates.append(("hobby", "Made a little time for an existing pastime."))
        # The character writes privately, not an invented reciprocal interaction.
        known = sorted({
            b if a == person.id else a
            for a, b in world.graph.edges
            if person.id in (a, b) and a != b
        })
        contacts = [cid for cid in known if cid in world.characters
                    and world.characters[cid].death_year is None
                    and world.characters[cid].birth_year <= world.current_year]
        if contacts:
            digest = hashlib.sha256(f"{world.seed}:{person.id}:{world.current_year}:{seq}:contact".encode()).digest()
            contact = world.characters[contacts[int.from_bytes(digest[:8], "big") % len(contacts)]]
            candidates.append(("contact_note", f"Made a private note to check in with {contact.name[:160]}."))
    digest = hashlib.sha256(f"{world.seed}:{person.id}:{world.current_year}:{seq}:ambient-v1".encode()).digest()
    kind, text = candidates[int.from_bytes(digest[:8], "big") % len(candidates)]
    return Moment(seq=seq, year=world.current_year, actor_id=person.id, kind=kind, text=text)


def transition(world: WorldState, previous: AmbientState | None, mode: Mode, now: int) -> AmbientState:
    """Pure transition: no world mutation; no catch-up before opt-in or after pause."""
    now = _clock(now)
    if mode not in ("enable", "pause", "collect"):
        raise ValueError("Unknown ambient operation")
    actor, year = world.protagonist_id, world.current_year
    if world.protagonist().death_year is not None:
        raise ValueError("This life has ended")
    if previous is not None and previous.seed != world.seed:
        raise ValueError("Ambient state belongs to another fictional world")
    if previous is not None and now < previous.clock:
        raise ValueError("Authoritative clock moved backward")
    if mode == "enable":
        if previous is not None and previous.enabled and (previous.actor_id, previous.year) == (actor, year):
            raise ValueError("Ambient life already enabled")
        return AmbientState(enabled=True, seed=world.seed, actor_id=actor, year=year, clock=now,
                            seq=previous.seq if previous else 0, skipped=previous.skipped if previous else 0,
                            records=previous.records if previous else ())
    if previous is None or not previous.enabled:
        raise ValueError("Ambient life is not enabled")
    if (previous.actor_id, previous.year) != (actor, year):
        raise ValueError("Re-enable ambient life for the current life and year")
    if mode == "pause":
        return previous.model_copy(update={"enabled": False, "clock": now})
    slots = (now - previous.clock) // INTERVAL
    if slots < 1:
        raise ValueError("No new ambient interval")
    count = min(slots, MAX_CATCHUP)
    records = tuple(_moment(world, previous.seq + n) for n in range(1, count + 1))
    return AmbientState(enabled=True, seed=world.seed, actor_id=actor, year=year,
                        clock=previous.clock + slots * INTERVAL,
                        seq=previous.seq + count, skipped=min(MAX_CLOCK, previous.skipped + slots - count),
                        records=(previous.records + records)[-MAX_RECORDS:])


def recap(world: WorldState, state: AmbientState | None, after: int = 0) -> dict:
    if type(after) is not int or not 0 <= after <= 1_000_000:
        raise ValueError("Invalid ambient cursor")
    if state is None:
        return {"enabled": False, "cursor": 0, "moments": [], "skipped": 0, "next_due": None, "last_clock": None}
    if state.seed != world.seed:
        raise ValueError("Ambient state belongs to another fictional world")
    if after > state.seq:
        raise ValueError("Ambient cursor is ahead of this life")
    enabled = state.enabled and (state.actor_id, state.year) == (world.protagonist_id, world.current_year)
    return {"enabled": enabled, "cursor": state.seq, "skipped": state.skipped,
            "last_clock": state.clock, "next_due": state.clock + INTERVAL if enabled else None,
            "older_moments_omitted": bool(state.records and after < state.records[0].seq - 1),
            "moments": [m.model_dump(mode="json") for m in state.records if m.seq > after],
            "note": "Recorded catch-up moments only; no annual actions or resource changes."}
