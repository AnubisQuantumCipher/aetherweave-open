"""SkillLadderAgent — concrete skill ladders growing on the exponential curve.

At age 8 the protagonist's empty ``skills_ladder`` is seeded with three
catalog entries chosen by trait affinity: each catalog entry projects onto
one TraitVector axis (openness, conscientiousness, curiosity, ...), and
selection weight scales with that axis so an open-and-curious child
gravitates toward programming/research/music while a high-extraversion
child gravitates toward public speaking and negotiation.

Each subsequent tick every entry in ``skills_ladder`` grows via
``tick_skill_exponential``. Practice intensity defaults to 1.0 and
gets bumped when a hobby with a matching id is active — engagement
level scales linearly into the intensity. The agent mirrors each
new level back into ``Character.skills`` so legacy callers reading
the simple float dict stay correct.

Determinism contract: the agent pulls ``rng_factory("skill_ladder")``
at the top of every tick and routes every random draw (catalog seed
sampling, tie-break jitter) through that instance. Catalog loading
is pure YAML + Pydantic so a replay at the same seed seeds the same
three skills.

Skip-slices key: ``skill_ladder`` is not in the engine's owned_slices
set, so this agent runs as a pure additive slice — it cannot collide
with inline biology / career / social / world chunks.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Character, Event, SkillProgress, TraitVector, WorldState
from aetherweave.simulation.rules.skills import tick_skill_exponential

_DEFAULT_CATALOG_PATH = (
    catalog_path("skills_catalog.yaml")
)

# Age at which the protagonist's skills_ladder is first seeded. Mirrors the
# AspirationsAgent _PICK_AGE pattern (16 there, 8 here) — concrete skill
# pursuits crystallize earlier than life-shaped aspirations.
_SEED_AGE: int = 8

# How many catalog entries get seeded at the pick age.
_SEED_COUNT: int = 3

# Hobby-driven practice scaling. A hobby with id matching a ladder skill id
# scales practice_intensity from 1.0 baseline up by hobby.engagement_level *
# this constant. engagement_level is clamped to [0, 1] by Hobby itself.
_HOBBY_INTENSITY_BOOST: float = 1.2

# Tie-break jitter range applied to selection weights so two equally-matched
# skills still resolve in a reproducible order across replays of the same
# seed. Small enough that a meaningful trait difference still dominates.
_SEED_JITTER: float = 0.01

# Level thresholds at which the agent emits a milestone Event for a skill.
# Aspirations count these via target_tag="skill_milestone" so progress only
# accrues once a skill is meaningfully advanced (level 3+), not on the first
# tick. Each threshold fires AT MOST once per skill per protagonist life.
_MILESTONE_THRESHOLDS: tuple[float, ...] = (3.0, 5.0, 7.0, 9.0)

# Skill-id → domain-specific tag map. Aspirations gate on these so e.g. the
# bestselling_author aspiration counts creative-skill milestones rather than
# any-skill milestones. A skill missing from this map only emits the generic
# "skill_milestone" tag — still counts toward master_craft.
_SKILL_DOMAIN: dict[str, str] = {
    "writing":         "creative_success",
    "painting":        "creative_success",
    "music":           "creative_success",
    "photography":     "creative_success",
    "fitness":         "athletic_milestone",
    "climbing":        "athletic_milestone",
    "programming":     "study_milestone",
    "research":        "study_milestone",
    "chess":           "study_milestone",
    "public_speaking": "leadership",
    "negotiation":     "leadership",
}

# Catalog trait axes the YAML may reference. Validated on load so a typo in
# the data file fails closed instead of silently never matching.
_TRAIT_AXES: frozenset[str] = frozenset({
    "openness", "conscientiousness", "extraversion", "agreeableness",
    "neuroticism", "ambition", "risk_tolerance", "traditionalism", "curiosity",
})


class SkillCatalogEntry(BaseModel):
    """One YAML entry. The catalog metadata that doesn't belong on the
    persisted SkillProgress model (the trait_affinity is only used for
    seeding selection at age 8).
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    name: str
    ceiling: float = Field(ge=0.0, le=10.0)
    learning_rate: float = Field(ge=0.0, le=1.0)
    trait_affinity: str


@lru_cache(maxsize=4)
def load_skills_catalog(path: Path | None = None) -> tuple[SkillCatalogEntry, ...]:
    """Load + cache the skills catalog. Returns a tuple so lru_cache stays
    hashable. Duplicate ids and unknown trait axes raise ValueError.
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "skills" not in raw:
        raise ValueError(f"skills catalog at {p} missing 'skills' top-level key")
    out: list[SkillCatalogEntry] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["skills"]):
        tpl = SkillCatalogEntry.model_validate(entry)
        if tpl.id in seen:
            raise ValueError(f"duplicate skill id '{tpl.id}' at index {idx}")
        if tpl.trait_affinity not in _TRAIT_AXES:
            raise ValueError(
                f"skill '{tpl.id}' uses unknown trait_affinity '{tpl.trait_affinity}'"
            )
        seen.add(tpl.id)
        out.append(tpl)
    return tuple(out)


def _affinity_weight(traits: TraitVector, entry: SkillCatalogEntry) -> float:
    """Selection weight for one catalog entry given the protagonist's traits.

    TraitVector axes live on -2..+2; we shift to a strictly-positive [0.1, 4.1]
    range so a deeply low-axis skill still has a non-zero chance of being
    seeded (otherwise a low-openness child could never randomly land on
    music, which is too rigid for a life sim).
    """
    raw = float(getattr(traits, entry.trait_affinity))
    return max(0.1, raw + 2.1)


def _hobby_intensity(prot: Character, skill_id: str) -> float:
    """Compute practice_intensity for a skill: 1.0 baseline, plus an additive
    bump from any hobby with a matching id scaled by engagement_level.
    A hobby fully engaged (1.0) yields baseline + boost; a half-engaged
    hobby yields baseline + 0.5 * boost.
    """
    intensity = 1.0
    for hobby in prot.hobbies:
        if hobby.id == skill_id:
            intensity += _HOBBY_INTENSITY_BOOST * hobby.engagement_level
    return intensity


class SkillLadderAgent(AgentBase):
    """Owns Character.skills_ladder: seed at age 8 + per-tick exponential growth.

    Holds a per-instance catalog cache so trait-weighted selection at the
    seed age is O(catalog_size) and tick-time skill lookup is O(1).
    """

    name = "skill_ladder"

    def __init__(self, name: str | None = None, catalog_path: Path | None = None) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path
        self._catalog: tuple[SkillCatalogEntry, ...] = load_skills_catalog(catalog_path)
        self._entries_by_id: dict[str, SkillCatalogEntry] = {e.id: e for e in self._catalog}
        # Set only on the fresh Director for an explicitly selected one-year plan.
        self.practice_focus: tuple[str, float] | None = None

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("skill_ladder")
        prot = world.protagonist()
        age = year - prot.birth_year

        # Seed catalog-driven skills the first time we reach the pick age
        # AND the protagonist has no catalog-known skill yet. The earlier
        # ``not prot.skills_ladder`` check was bypassed by EducationAgent,
        # which inserts ``skills_ladder['general']`` at age 5 — so the
        # catalog seed never ran and aspirations stayed unreachable.
        # ``general`` is NOT in the catalog so it doesn't gate the seed.
        if age == _SEED_AGE and not any(
            sid in self._entries_by_id for sid in prot.skills_ladder
        ):
            self._seed_initial_skills(prot, rng)

        events: list[Event] = []
        for skill_id, progress in prot.skills_ladder.items():
            prior_level = progress.level
            intensity = _hobby_intensity(prot, skill_id)
            if self.practice_focus is not None and skill_id == self.practice_focus[0]:
                intensity += max(0.0, min(0.75, self.practice_focus[1]))
            progress.level = tick_skill_exponential(
                progress.level,
                ceiling=progress.ceiling,
                learning_rate=progress.learning_rate,
                practice_intensity=intensity,
            )
            # Mirror into the legacy float-dict surface so callers still
            # reading Character.skills (rules/skills.py promotion math,
            # aspirations skill_floor checks) see the same level.
            prot.skills[skill_id] = progress.level
            for threshold in _MILESTONE_THRESHOLDS:
                if prior_level < threshold <= progress.level:
                    events.append(self._milestone_event(year, skill_id, threshold, prot.id))
        self.practice_focus = None
        return events

    @staticmethod
    def _milestone_event(year: int, skill_id: str, level: float, actor_id: str | None = None) -> Event:
        """One milestone-Event per (skill, threshold) crossing.

        The generic "skill_milestone" tag is what AspirationsAgent counts
        for the master_craft long-arc goal. The optional domain tag (when
        the skill has one in _SKILL_DOMAIN) routes the same milestone to
        the right specialist aspiration: creative_success for writing/
        painting/music/photography, athletic_milestone for fitness/
        climbing, study_milestone for programming/research/chess,
        leadership for public_speaking/negotiation.
        """
        tags = ["skill_milestone", skill_id]
        domain = _SKILL_DOMAIN.get(skill_id)
        if domain is not None:
            tags.append(domain)
        return Event(
            year=year,
            category="career",
            title=f"Crossed {skill_id} skill {int(level)}",
            description=(
                f"Years of practice pay off — {skill_id} hits level {int(level)}."
            ),
            actor_id=actor_id,
            tags=tags,
            ripple_horizon=1,
            impacts={"mental_stability": 1.5}, origin="agent:skill_ladder",
        )

    def _seed_initial_skills(self, prot: Character, rng) -> None:
        """Pick _SEED_COUNT distinct catalog entries weighted by trait affinity
        and append fresh SkillProgress rows to the protagonist's ladder.

        Uses rejection sampling (rng.choices repeat-then-dedup) rather than
        rng.sample so the weights actually shape selection. Tiny jitter keeps
        the ordering stable across replays without flattening the weight curve.
        """
        weights = [
            _affinity_weight(prot.traits, e) + (rng.random() - 0.5) * 2.0 * _SEED_JITTER
            for e in self._catalog
        ]
        # Clamp negative jitter results back above zero so rng.choices accepts them.
        weights = [max(0.01, w) for w in weights]

        picked_ids: list[str] = []
        candidates = list(self._catalog)
        local_weights = list(weights)
        for _ in range(min(_SEED_COUNT, len(candidates))):
            choice = rng.choices(candidates, weights=local_weights, k=1)[0]
            picked_ids.append(choice.id)
            idx = candidates.index(choice)
            candidates.pop(idx)
            local_weights.pop(idx)

        for skill_id in picked_ids:
            entry = self._entries_by_id[skill_id]
            prot.skills_ladder[skill_id] = SkillProgress(
                skill=skill_id,
                level=0.0,
                ceiling=entry.ceiling,
                learning_rate=entry.learning_rate,
            )
            prot.skills.setdefault(skill_id, 0.0)


__all__ = ["SkillLadderAgent", "SkillCatalogEntry", "load_skills_catalog"]
