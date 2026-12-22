"""CrimeAgent — probabilistic criminal incident slice of the per-year tick.

Each tick rolls a low-probability crime gate. The gate is suppressed by
conscientiousness (a careful person almost never offends) and amplified
by negative ``fulfillment`` reputation (a person whose life feels empty
is materially more likely to take a destructive shortcut). On a hit the
agent draws a weighted entry from ``data/crime_catalog.yaml`` whose age
range covers the protagonist, appends a CrimeRecord to
``Character.criminal_history``, and — if the record's caught probability
hits — emits a ``category='chaos'`` Event with ``tags=['crime','arrest']``
and a multi-year ripple horizon so ConsequenceAgent can carry the
downstream pressure. Sentence years are tracked via an ``in_prison``
coping_trait marker, with one ``imprisoned`` Event emitted per prison
year the protagonist is still serving.

Determinism: every random draw goes through ``rng_factory("crime")``.
The catalog is loaded once via lru_cache (same pattern as the event +
ribbon catalogs).
"""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import CrimeRecord, Event, WorldState

_DEFAULT_CATALOG_PATH = (
    catalog_path("crime_catalog.yaml")
)

# Base annual probability a tick rolls ANY crime. Conscientiousness scales
# this down; negative fulfillment scales it up. Tuned so a low-cons, low-
# fulfillment protagonist averages a couple of incidents per decade while
# a high-cons protagonist effectively never offends.
_BASE_CRIME_P: float = 0.005
_CONS_MULT_GAIN: float = 2.0
_FULFILLMENT_FLOOR_GAIN: float = 1.5

# Prison marker carried on coping_traits while a sentence is being served.
# The trait persists exactly ``sentence_years`` ticks then is removed.
_PRISON_TRAIT_PREFIX: str = "in_prison:"


class CrimeEntry(BaseModel):
    """One YAML entry. Validated on load."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    kind: str
    severity: float = Field(ge=0.0, le=1.0)
    age_min: int = Field(ge=0, le=120)
    age_max: int = Field(ge=0, le=120)
    caught_p: float = Field(ge=0.0, le=1.0)
    sentence_years: int = Field(ge=0, le=50)
    weight: float = Field(default=1.0, gt=0.0)


@lru_cache(maxsize=4)
def load_crime_catalog(path: Path | None = None) -> tuple[CrimeEntry, ...]:
    """Load + cache the crime catalog. Tuple keeps the cache hashable.

    Raises FileNotFoundError if missing; ValueError on duplicate id or
    inverted age range — same defensive contract as the event catalog.
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "crimes" not in raw:
        raise ValueError(f"crime catalog at {p} missing 'crimes' top-level key")
    out: list[CrimeEntry] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["crimes"]):
        ce = CrimeEntry.model_validate(entry)
        if ce.id in seen:
            raise ValueError(f"duplicate crime id '{ce.id}' at index {idx}")
        if ce.age_max < ce.age_min:
            raise ValueError(f"crime '{ce.id}' has age_max < age_min")
        seen.add(ce.id)
        out.append(ce)
    return tuple(out)


class CrimeAgent(AgentBase):
    """Owns probabilistic criminal incidents + prison-year emission.

    Reads ``traits.conscientiousness`` and ``reputation.fulfillment``;
    writes ``criminal_history``, ``coping_traits`` (in_prison marker),
    and emits ``category='chaos'`` Events when arrests + prison years
    occur.
    """

    name = "crime"

    def __init__(
        self,
        name: str | None = None,
        catalog_path: Path | None = None,
    ) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path

    def _catalog(self) -> tuple[CrimeEntry, ...]:
        return load_crime_catalog(self._catalog_path)

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("crime")
        prot = world.protagonist()
        age = year - prot.birth_year
        events: list[Event] = []

        events.extend(self._tick_prison(prot, year))

        if world.schema_version >= 2:
            from aetherweave.simulation.life_context import derive_life_context
            # Conviction windows are authoritative even for old records
            # lacking the auxiliary in_prison coping trait.
            if derive_life_context(world).status in {"incarcerated", "hospitalized", "deceased"}:
                return events
        if self._currently_imprisoned(prot):
            return events

        crime_prob = self._crime_probability(prot)
        if rng.random() >= crime_prob:
            return events

        entry = self._pick_entry(age, rng)
        if entry is None:
            return events

        caught = rng.random() < entry.caught_p
        record = CrimeRecord(
            year=year,
            kind=entry.kind,
            severity=entry.severity,
            caught=caught,
            sentence_years=entry.sentence_years if caught else 0,
        )
        prot.criminal_history.append(record)

        if caught:
            events.append(Event(
                year=year,
                category="chaos",
                title=f"Arrested: {entry.kind}",
                description=(
                    f"At {age}, {prot.name} is arrested for {entry.kind}"
                    f" (severity {entry.severity:.2f})."
                ),
                actor_id=prot.id,
                tags=["crime", "arrest", entry.id],
                ripple_horizon=6, origin="agent:crime",
            ))
            if entry.sentence_years > 0:
                prot.coping_traits.append(
                    f"{_PRISON_TRAIT_PREFIX}{entry.sentence_years}"
                )

        return events

    @staticmethod
    def _crime_probability(prot) -> float:
        """Map traits + reputation + emotion to an annual offense probability.

        Conscientiousness is normalized from its native -2..+2 range into
        a 0..1 "carefulness" scale, then ``max(0, 1 - carefulness) * 2.0``
        multiplies the base rate (mirrors the audit-note formula). A
        negative fulfillment reputation adds an emptiness amplifier so a
        well-off life rarely offends and a hollow one materially does.

        Emotion gate: anger + disgust lift the rate (acting out from
        rage / contempt); fear cuts it (criminals scared of consequences
        offend less); joy cuts it (content people don't lash out). The
        emo multiplier is bounded to [0.7, 1.6] so emotion biases but
        doesn't dominate the conscientiousness floor.
        """
        cons_unit = max(0.0, min(1.0, (prot.traits.conscientiousness + 2.0) / 4.0))
        cons_mult = max(0.0, 1.0 - cons_unit) * _CONS_MULT_GAIN
        fulfillment_deficit = max(0.0, -prot.reputation.fulfillment)
        fulfillment_mult = 1.0 + _FULFILLMENT_FLOOR_GAIN * fulfillment_deficit
        emo = prot.emotions
        emo_raw = 1.0 + (emo.anger + emo.disgust) * 0.40 - (emo.fear + emo.joy) * 0.20
        emo_mult = max(0.70, min(1.60, emo_raw))
        return _BASE_CRIME_P * cons_mult * fulfillment_mult * emo_mult

    def _pick_entry(self, age: int, rng: random.Random) -> CrimeEntry | None:
        eligible = [e for e in self._catalog() if e.age_min <= age <= e.age_max]
        if not eligible:
            return None
        weights = [e.weight for e in eligible]
        return rng.choices(eligible, weights=weights, k=1)[0]

    def _tick_prison(self, prot, year: int) -> list[Event]:
        """Decrement any active in_prison sentence by one year.

        While the trait is present the protagonist serves; we emit one
        ``imprisoned`` Event per served year so the timeline reads
        honestly. Sentence reaching zero removes the marker.
        """
        events: list[Event] = []
        new_traits: list[str] = []
        for trait in prot.coping_traits:
            if not trait.startswith(_PRISON_TRAIT_PREFIX):
                new_traits.append(trait)
                continue
            remaining = int(trait.removeprefix(_PRISON_TRAIT_PREFIX))
            events.append(Event(
                year=year,
                category="chaos",
                title="Year served",
                description=f"{prot.name} serves another year of their sentence.",
                tags=["crime", "imprisoned"],
                ripple_horizon=1, origin="agent:crime",
            ))
            remaining -= 1
            if remaining > 0:
                new_traits.append(f"{_PRISON_TRAIT_PREFIX}{remaining}")
        prot.coping_traits = new_traits
        return events

    @staticmethod
    def _currently_imprisoned(prot) -> bool:
        return any(t.startswith(_PRISON_TRAIT_PREFIX) for t in prot.coping_traits)


__all__ = ["CrimeAgent", "CrimeEntry", "load_crime_catalog"]
