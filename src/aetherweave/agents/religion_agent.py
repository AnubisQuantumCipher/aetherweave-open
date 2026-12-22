"""ReligionAgent — once-per-life faith choice + per-tick resilience bump.

Each protagonist gets ONE faith-affiliation decision at age 18:
  - 50% secular (``religion_id`` stays ``None``)
  - 50% adopt a religion from ``data/religions_catalog.yaml``, weighted
    toward an inherited family religion when a parent has one
    already, otherwise uniform.

Once a religion is set (any non-None ``religion_id``), every subsequent
tick applies a small resilience bump:
  - ``health.mental_stability += 0.005``  (clamped to [0, 100])
  - ``health.stress_load     -= 0.005``  (clamped to [0, 1])

A small annual "Holiday observance" event fires at 5% probability for
religious protagonists. Secular protagonists emit nothing on later ticks.

Determinism contract: every random draw routes through
``rng_factory("religion")`` so a replay at the same seed picks the same
faith and the same observance-year cadence.

Catalog: loaded lazily by ``load_religion_catalog`` with ``lru_cache``,
mirroring the EventCurator / LegacyAgent pattern. Fail closed on a
malformed YAML or duplicate id so a typo can't ship silently.
"""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

import yaml

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, Religion, WorldState

_DEFAULT_CATALOG_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "religions_catalog.yaml"
)

# Age at which the once-per-life choice fires. Matches the
# AspirationsAgent age-16 model in spirit — a young-adult anchor where
# the player can lock identity without fighting earlier childhood ticks.
_CHOICE_AGE: int = 18

# Probability that the choice is secular vs. picking from the catalog.
_SECULAR_PROBABILITY: float = 0.5

# Weight applied to a religion that already appears on a known parent.
# Heritage-leaning: not absolute (some kids leave the faith), but strong.
_FAMILY_WEIGHT: float = 4.0
_NON_FAMILY_WEIGHT: float = 1.0

# Per-tick resilience nudges for any protagonist with a religion_id.
_MENTAL_STABILITY_BUMP: float = 0.005
_STRESS_RELIEF: float = 0.005

# Annual holiday observance probability + event shape.
_OBSERVANCE_PROBABILITY: float = 0.05


@lru_cache(maxsize=4)
def load_religion_catalog(path: Path | None = None) -> tuple[Religion, ...]:
    """Parse + validate the religion catalog.

    Same defensive contract as ``load_ribbon_catalog`` / EventCurator's
    catalog loader: malformed top-level, missing key, or duplicate id all
    raise ``ValueError`` rather than silently dropping entries.
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "religions" not in raw:
        raise ValueError(f"religion catalog at {p} missing 'religions' top-level key")
    out: list[Religion] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["religions"]):
        rel = Religion.model_validate(entry)
        if rel.id in seen:
            raise ValueError(f"duplicate religion id '{rel.id}' at index {idx}")
        seen.add(rel.id)
        out.append(rel)
    return tuple(out)


def _family_religion_ids(world: WorldState) -> set[str]:
    """Return religion_ids set on any character marked as a seeded parent.

    The bootstrap social circle stores parents under the id convention
    ``father_of_<id>`` / ``mother_of_<id>`` (see engine._seed_initial_
    social_circle). We sweep those keys directly — no FamilyTree
    construction needed, and it stays correct on a freshly created world
    where no real parent_child edges have been wired yet.
    """
    pid = world.protagonist_id
    out: set[str] = set()
    for prefix in ("father_of_", "mother_of_"):
        parent = world.characters.get(f"{prefix}{pid}")
        if parent is not None and parent.religion_id is not None:
            out.add(parent.religion_id)
    return out


class ReligionAgent(AgentBase):
    """Owns the at-18 faith choice + per-tick resilience bump.

    Holds a small ``_choice_made`` set keyed by protagonist id so a
    re-tick at age 18 (e.g. determinism replay) doesn't re-roll the
    choice. The authoritative state lives on
    ``Character.religion_id`` — the set is just a fast guard against
    double-application within a single Director instance.
    """

    name = "religion"

    def __init__(self, catalog_path: Path | None = None) -> None:
        super().__init__()
        self._catalog: tuple[Religion, ...] = load_religion_catalog(catalog_path)
        self._choice_made: set[str] = set()

    @property
    def catalog(self) -> tuple[Religion, ...]:
        return self._catalog

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("religion")
        prot = world.protagonist()
        age = year - prot.birth_year
        events: list[Event] = []

        if age == _CHOICE_AGE and prot.id not in self._choice_made:
            choice_event = self._make_choice(world, year, rng)
            self._choice_made.add(prot.id)
            if choice_event is not None:
                events.append(choice_event)

        if prot.religion_id is not None:
            # Resilience bump — direct assignment goes through Pydantic's
            # validate_assignment on HealthState so the clamps are
            # enforced even if we drift outside the band.
            new_mental = min(100.0, prot.health.mental_stability + _MENTAL_STABILITY_BUMP)
            new_stress = max(0.0, prot.health.stress_load - _STRESS_RELIEF)
            prot.health.mental_stability = new_mental
            prot.health.stress_load = new_stress

            if rng.random() < _OBSERVANCE_PROBABILITY:
                events.append(self._observance_event(prot.religion_id, prot.name, year))

        return events

    def _make_choice(
        self, world: WorldState, year: int, rng: random.Random
    ) -> Event | None:
        """Roll the once-per-life faith decision.

        50/50 secular vs. catalog draw; catalog draw is weighted toward a
        parent's religion if any is set. Returns the decision Event on a
        non-secular pick, or None when the protagonist stays secular
        (no event keeps the log uncluttered for the common case).
        """
        prot = world.protagonist()
        if rng.random() < _SECULAR_PROBABILITY:
            prot.religion_id = None
            return None

        family = _family_religion_ids(world)
        weights = [
            _FAMILY_WEIGHT if r.id in family else _NON_FAMILY_WEIGHT
            for r in self._catalog
        ]
        pick = rng.choices(self._catalog, weights=weights, k=1)[0]
        prot.religion_id = pick.id
        return Event(
            year=year,
            category="social",
            title=f"Embraced {pick.name}",
            description=(
                f"At {_CHOICE_AGE}, {prot.name} commits to {pick.name} "
                "as a lifelong faith identity."
            ),
            tags=["religion", "choice", pick.id], origin="agent:religion",
        )

    @staticmethod
    def _observance_event(religion_id: str, name: str, year: int) -> Event:
        return Event(
            year=year,
            category="social",
            title="Holiday observance",
            description=(
                f"{name} observes a holiday of their {religion_id} faith "
                "with quiet ritual and community."
            ),
            tags=["religion", "observance", religion_id], origin="agent:religion",
        )


__all__ = ["ReligionAgent", "load_religion_catalog"]
