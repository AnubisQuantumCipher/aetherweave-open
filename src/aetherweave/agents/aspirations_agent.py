"""AspirationsAgent — Sims-style multi-year goals.

At age 16 the agent inspects the protagonist's TraitVector, ranks every
aspiration template by the matched axis, and assigns the top-N (3). Each
subsequent tick counts events emitted this year whose tags include the
template's target_tag and converts that into per-aspiration progress in
[0.0, 1.0]. When an aspiration reaches 1.0 it flips to achieved and the
agent emits a celebration Event with a positive mental_stability impact.

Determinism contract: every random draw goes through
``rng_factory("aspirations")``. The only randomness used is a tiny
tie-breaking jitter on the trait-rank score so two aspirations sharing
the same matched axis still resolve in a reproducible order across
replays. Catalog loading is pure YAML + Pydantic.

Persistence note: ``Aspiration`` (models/aspirations.py) currently
carries only {id, title, target_year, progress, achieved}. Catalog
metadata (target_tag, required_count, required_skill_floor) lives in
the agent's lru-cached template tuple and is looked up by id at tick
time. This keeps existing saves loadable without a schema bump.
"""
from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Aspiration, Event, TraitVector, WorldState

_DEFAULT_CATALOG_PATH = (
    catalog_path("aspirations_catalog.yaml")
)

# Age at which the protagonist first picks aspirations. Mirrors Sims-style
# "teen → young adult" transition.
_PICK_AGE = 16
# How many top-matched aspirations a protagonist gets at the pick age.
_TOP_N = 3
# Tiny tie-break jitter range. Small enough that a 0.5-point trait
# difference still dominates ordering.
_TRAIT_JITTER = 0.01

# Trait axes the catalog may reference. Validated on load so a typo in
# the YAML fails closed instead of silently never matching.
_TRAIT_AXES: frozenset[str] = frozenset({
    "openness", "conscientiousness", "extraversion", "agreeableness",
    "neuroticism", "ambition", "risk_tolerance", "traditionalism", "curiosity",
})


class MilestoneTemplate(BaseModel):
    """One ordered sub-goal of an aspiration. Reached when the running
    event log contains ``required_count`` events tagged ``target_tag``.
    Milestones gate sequentially — milestone N+1 cannot be reached before
    milestone N — so the aspiration reads as a graduated ladder."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    title: str
    target_tag: str
    required_count: int = Field(gt=0)


class AspirationTemplate(BaseModel):
    """One YAML entry. Catalog-only metadata that doesn't belong on the
    persisted Aspiration model.

    ``milestones`` (optional) turns the aspiration into an ordered tree:
    when present, the agent walks the milestones sequentially and the
    aspiration completes when the last one is reached. ``reward_trait``
    (optional) is a small, bounded personality bump applied once on full
    completion — the "terminal reward trait" of the long arc.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    title: str
    target_tag: str
    required_count: int = Field(gt=0)
    trait_match: str
    required_skill_floor: dict[str, float] | None = None
    milestones: list[MilestoneTemplate] | None = None
    reward_trait: dict[str, float] | None = None


@lru_cache(maxsize=4)
def load_aspirations_catalog(path: Path | None = None) -> tuple[AspirationTemplate, ...]:
    """Load + cache the aspiration catalog. Returns a tuple so lru_cache
    stays hashable. Mirrors load_ribbon_catalog's defensive contract:
    duplicate ids and unknown trait axes raise ValueError.
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "aspirations" not in raw:
        raise ValueError(f"aspirations catalog at {p} missing 'aspirations' top-level key")
    out: list[AspirationTemplate] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["aspirations"]):
        tpl = AspirationTemplate.model_validate(entry)
        if tpl.id in seen:
            raise ValueError(f"duplicate aspiration id '{tpl.id}' at index {idx}")
        if tpl.trait_match not in _TRAIT_AXES:
            raise ValueError(
                f"aspiration '{tpl.id}' uses unknown trait_match '{tpl.trait_match}'"
            )
        # Validate milestone ids are unique within the aspiration so the
        # append-only completion latch can't be ambiguous.
        if tpl.milestones:
            ms_seen: set[str] = set()
            for ms in tpl.milestones:
                if ms.id in ms_seen:
                    raise ValueError(
                        f"aspiration '{tpl.id}' has duplicate milestone id '{ms.id}'"
                    )
                ms_seen.add(ms.id)
        # reward_trait axes must be real TraitVector fields — fail closed
        # on a typo rather than silently never applying the reward.
        if tpl.reward_trait:
            for axis in tpl.reward_trait:
                if axis not in _TRAIT_AXES:
                    raise ValueError(
                        f"aspiration '{tpl.id}' reward_trait uses unknown axis '{axis}'"
                    )
        seen.add(tpl.id)
        out.append(tpl)
    return tuple(out)


def _rank_score(traits: TraitVector, template: AspirationTemplate, jitter: float) -> float:
    """Score a template against personality. Higher is better.
    Big-Five axes (-2..+2) project directly; jitter breaks ties.
    """
    return float(getattr(traits, template.trait_match)) + jitter


class AspirationsAgent(AgentBase):
    """Owns Character.aspirations: assignment at age 16 + per-tick progress.

    Catalog lookup ``_templates_by_id`` keeps the tick path O(1) per
    aspiration. Progress math: every tick we recount matching events
    across the whole event_log and set progress to
    min(1.0, count / required_count). Cumulative recount instead of an
    incremental counter means a replay at the same seed reproduces
    progress exactly, regardless of how event order settled across
    agents that tick.
    """

    name = "aspirations"

    def __init__(self, name: str | None = None, catalog_path: Path | None = None) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path
        self._templates_by_id: dict[str, AspirationTemplate] = {
            t.id: t for t in load_aspirations_catalog(catalog_path)
        }

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("aspirations")
        prot = world.protagonist()
        age = year - prot.birth_year

        events: list[Event] = []

        # One-shot assignment at the pick age, only if the slot is empty.
        if age == _PICK_AGE and not prot.aspirations:
            self._assign_top_matches(prot.traits, prot.aspirations, year, rng)

        for asp in prot.aspirations:
            if asp.achieved:
                continue
            tpl = self._templates_by_id.get(asp.id)
            if tpl is None:
                continue
            if not self._skill_floor_met(prot.skills, tpl):
                continue
            if tpl.milestones:
                events.extend(self._tick_milestones(world, prot, asp, tpl, year))
            else:
                events.extend(self._tick_single_bar(world, prot, asp, tpl, year))
        return events

    # ------------------------------------------------------------------
    # Progress paths
    # ------------------------------------------------------------------

    def _tick_single_bar(self, world, prot, asp, tpl, year) -> list[Event]:
        """Legacy single-progress-bar path (no milestone tree). Cumulative
        recount across the whole event log → progress in [0, 1]."""
        observed = _count_tag_matches(world.event_log, tpl.target_tag)
        asp.progress = min(1.0, observed / float(tpl.required_count))
        if asp.progress >= 1.0:
            return [self._complete(world, prot, asp, tpl, year)]
        return []

    def _tick_milestones(self, world, prot, asp, tpl, year) -> list[Event]:
        """Ordered milestone walk. Advance through every milestone whose
        threshold is met, in sequence, emitting one event per newly-reached
        milestone. Completing the final milestone completes the aspiration.

        Sequential gating: a milestone is only considered once all earlier
        milestones are done. Cumulative tag recount keeps it replay-safe.
        """
        events: list[Event] = []
        completed = list(asp.milestones_completed)
        completed_set = set(completed)
        # Walk milestones in catalog order; the first not-yet-completed one
        # is the active sub-goal. Advance as far as the event log allows.
        for ms in tpl.milestones:
            if ms.id in completed_set:
                continue
            observed = _count_tag_matches(world.event_log, ms.target_tag)
            if observed >= ms.required_count:
                completed.append(ms.id)
                completed_set.add(ms.id)
                events.append(Event(
                    year=year,
                    category="social",
                    title=f"Milestone: {ms.title}",
                    description=(
                        f"{prot.name} reaches a milestone toward "
                        f"{tpl.title.lower()}: {ms.title.lower()}."
                    ),
                    actor_id=prot.id,
                    tags=["aspiration", "milestone", asp.id, ms.id],
                    ripple_horizon=1,
                    impacts={"mental_stability": 2.0},
                    origin="agent:aspirations",
                ))
            else:
                # Sequential gate: stop at the first unmet milestone.
                break
        asp.milestones_completed = completed
        asp.progress = min(1.0, len(completed) / float(len(tpl.milestones)))
        if len(completed) >= len(tpl.milestones) and not asp.achieved:
            events.append(self._complete(world, prot, asp, tpl, year))
        return events

    def _complete(self, world, prot, asp, tpl, year) -> Event:
        """Flip the aspiration to achieved, apply the terminal reward
        trait (bounded), and return the celebration event."""
        asp.achieved = True
        asp.progress = 1.0
        self._apply_reward_trait(prot, tpl)
        return Event(
            year=year,
            category="social",
            title=f"Achieved: {tpl.title}",
            description=(
                f"After years of effort, {prot.name} reaches "
                f"the long-arc goal: {tpl.title.lower()}."
            ),
            actor_id=prot.id,
            tags=["aspiration", "achievement", asp.id],
            ripple_horizon=2,
            impacts={"mental_stability": 5.0},
            origin="agent:aspirations",
        )

    @staticmethod
    def _apply_reward_trait(prot, tpl) -> None:
        """Apply the aspiration's terminal reward trait once, clamped to
        the TraitVector [-2, 2] band. Silent when no reward is defined."""
        if not tpl.reward_trait:
            return
        traits = prot.traits
        for axis, delta in tpl.reward_trait.items():
            current = float(getattr(traits, axis))
            setattr(traits, axis, max(-2.0, min(2.0, current + float(delta))))

    def _assign_top_matches(
        self,
        traits: TraitVector,
        slot: list[Aspiration],
        year: int,
        rng,
    ) -> None:
        """Pick top-N templates by trait-match score and append to slot."""
        scored: list[tuple[float, AspirationTemplate]] = []
        for tpl in self._templates_by_id.values():
            jitter = (rng.random() - 0.5) * 2.0 * _TRAIT_JITTER
            scored.append((_rank_score(traits, tpl, jitter), tpl))
        # Sort high-to-low; id asc breaks any residual tie deterministically.
        scored.sort(key=lambda pair: (-pair[0], pair[1].id))
        for _, tpl in scored[:_TOP_N]:
            slot.append(Aspiration(
                id=tpl.id,
                title=tpl.title,
                target_year=year + 20,
                progress=0.0,
                achieved=False,
            ))

    @staticmethod
    def _skill_floor_met(skills: dict[str, float], tpl: AspirationTemplate) -> bool:
        """Aspirations with a required_skill_floor stall their progress
        until the protagonist actually meets the floor. Missing skill =
        not met (floor of 0 in the dict).
        """
        if not tpl.required_skill_floor:
            return True
        for skill_name, floor in tpl.required_skill_floor.items():
            if skills.get(skill_name, 0.0) < floor:
                return False
        return True


def _count_tag_matches(events: Iterable[Event], tag: str) -> int:
    """Count every event in the log whose tag list contains ``tag``.

    Cumulative on purpose: an aspiration's progress is a fresh recount
    against the running event log every tick. Idempotent under replays
    because the event_log is deterministic per seed.
    """
    return sum(1 for ev in events if tag in ev.tags)


__all__ = [
    "AspirationsAgent",
    "AspirationTemplate",
    "MilestoneTemplate",
    "load_aspirations_catalog",
]
