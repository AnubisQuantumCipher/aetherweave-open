"""LegacyAgent — postmortem ribbon evaluator.

A ribbon is a designer-authored predicate-bundle in
``data/legacy_ribbons.yaml`` that pattern-matches a finished (or paused)
life against a small DSL of scalar criteria. LegacyAgent.evaluate scans
the world + protagonist final state, walks every loaded ribbon, and
returns the subset whose criteria all pass.

Design contract:

  - Pure rules. No RNG, no I/O. Loads + caches the catalog once via
    ``lru_cache`` on the Path, same pattern as EventCurator.
  - Fail closed. An unknown criterion key NEVER auto-passes — the whole
    ribbon is rejected. That way a typo in the YAML can't silently hand
    the player an unearned ribbon. Operators see the typo when the
    expected ribbon never shows.
  - No mutation. ``evaluate`` is a read-only projection. The postmortem
    UI calls it once at modal compose time.

Determinism: evaluation is fully determined by the world snapshot
(no random draws), so the same finished life yields the same ribbon
set on every re-evaluation.
"""
from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase
from aetherweave.models import Character, WorldState

_DEFAULT_RIBBON_PATH = (
    catalog_path("legacy_ribbons.yaml")
)

# Tags that indicate a "risk-taking" event for the risk_events_min
# criterion. We treat the chaos category itself as a risk signal (those
# are the "brush with the law", catastrophe-class events by design) and
# add a small allowlist of risk-coded tags. Kept narrow so the criterion
# is meaningful — every life would clear "had one stressful event."
_RISK_TAGS: frozenset[str] = frozenset({"chaos", "trauma", "accident", "fear"})
_RISK_CATEGORIES: frozenset[str] = frozenset({"chaos"})


class Ribbon(BaseModel):
    """One YAML entry. Validated on load."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    title: str
    description: str
    criteria: dict[str, float | int | str] = Field(default_factory=dict)


@lru_cache(maxsize=4)
def load_ribbon_catalog(path: Path | None = None) -> tuple[Ribbon, ...]:
    """Load + cache the ribbon catalog. Returns a tuple so the cache stays hashable.

    Raises FileNotFoundError if the file is missing; ValueError when an
    entry is malformed or carries a duplicate id (same defensive contract
    the event catalog uses).
    """
    p = path if path is not None else _DEFAULT_RIBBON_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "ribbons" not in raw:
        raise ValueError(f"ribbon catalog at {p} missing 'ribbons' top-level key")
    out: list[Ribbon] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["ribbons"]):
        rib = Ribbon.model_validate(entry)
        if rib.id in seen:
            raise ValueError(f"duplicate ribbon id '{rib.id}' at index {idx}")
        seen.add(rib.id)
        out.append(rib)
    return tuple(out)


# ----------------------------------------------------------------------
# Projection helpers — derive scalar facts from the world snapshot.
# ----------------------------------------------------------------------


def _final_age(world: WorldState, prot: Character) -> int:
    """Age at death, or current age if still alive."""
    end_year = prot.death_year if prot.death_year is not None else world.current_year
    return max(0, end_year - prot.birth_year)


def _children_count(world: WorldState) -> int:
    """Direct living children. Mirrors the postmortem 'continue as child'
    eligibility list so a ribbon that mentions children agrees with what
    the player sees on screen.

    Lazy import: ``aetherweave.simulation`` imports the agents package at
    module load (Director registers BiologyAgent, FamilyAgent, etc.), so
    a top-level import here would close a cycle.
    """
    from aetherweave.simulation import living_children_of_protagonist

    return len(living_children_of_protagonist(world))


def _marriage_years(world: WorldState, prot: Character) -> int:
    """Years from marriage to death (or current year). 0 if never married."""
    marriage_year = prot.values_alignment.get("marriage_year")
    if marriage_year is None:
        return 0
    end_year = prot.death_year if prot.death_year is not None else world.current_year
    return max(0, int(end_year) - int(marriage_year))


def _top_value(prot: Character) -> str | None:
    """Name of the highest-weighted value, or None if values_alignment is
    empty / non-numeric. Ties break by sorted key for determinism."""
    # We only consider the four canonical values; marriage_year etc. live
    # in the same dict but aren't 'values' in the gameplay sense.
    canonical = {"family", "achievement", "freedom", "stability"}
    scored = [(k, v) for k, v in prot.values_alignment.items() if k in canonical]
    if not scored:
        return None
    scored.sort(key=lambda kv: (-kv[1], kv[0]))
    return scored[0][0]


def _risk_event_count(world: WorldState, prot: Character) -> int:
    """Events in the protagonist's lifetime that read as risk-coded.

    A risk event = category in _RISK_CATEGORIES OR any tag in _RISK_TAGS.
    We bound the scan to the protagonist's lifetime so a long-running
    world (post-continue-as-child) doesn't bleed prior-life risk events
    into the new protagonist's tally.
    """
    end_year = prot.death_year if prot.death_year is not None else world.current_year
    count = 0
    for ev in world.event_log:
        if ev.year < prot.birth_year or ev.year > end_year:
            continue
        if ev.category in _RISK_CATEGORIES:
            count += 1
            continue
        if any(t in _RISK_TAGS for t in ev.tags):
            count += 1
    return count


# ----------------------------------------------------------------------
# Criterion DSL.
# ----------------------------------------------------------------------

# Each operator is a callable (world, prot, threshold) -> bool. Threshold
# is whatever the YAML carries: float/int for numeric predicates, str for
# the categorical `top_value`. The dispatch is a flat dict so adding a
# new criterion is one line + one operator function.
_OperatorFn = Callable[[WorldState, Character, "float | int | str"], bool]


def _op_final_age_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _final_age(world, prot) >= float(t)


def _op_final_age_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _final_age(world, prot) <= float(t)


def _op_career_events_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return len(prot.career.history) >= int(t)


def _op_distinct_occupations_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Count distinct occupation titles held over the career.

    Hire, pivot, and fire entries each carry the title held at the
    time, while promo / flat reuse the current title; counting unique
    titles in ``career.history`` therefore equals the number of
    *roles* held — the right structural signal for "Serial Pivoter".
    A solo founder who logs eight flat years under one title scores 1
    here; a career-hopper who picks up Account Manager → Engineer →
    Designer scores 3 even with a shorter total history.
    Empty histories trivially score 0 so the criterion fails closed.
    """
    titles = {ev.title for ev in prot.career.history if ev.title}
    return len(titles) >= int(t)


def _op_career_pivots_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Strict pivot count: ``kind == 'pivot'`` entries only.

    Complements ``distinct_occupations_min`` — distinct-titles counts
    every new role (including the first hire and any post-fire
    rehire), this one isolates the deliberate sector-switches the
    CareerAgent emits as the ``pivot`` outcome. Both criteria let a
    designer pick the signal that matches the ribbon's spirit.
    """
    return sum(1 for ev in prot.career.history if ev.kind == "pivot") >= int(t)


def _op_chronic_conditions_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return len(prot.health.chronic_conditions) <= int(t)


def _op_chronic_conditions_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return len(prot.health.chronic_conditions) >= int(t)


def _op_children_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _children_count(world) >= int(t)


def _op_children_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _children_count(world) <= int(t)


def _op_marriage_years_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _marriage_years(world, prot) >= int(t)


def _op_marriage_years_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _marriage_years(world, prot) <= int(t)


def _op_reputation_legal_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return prot.reputation.legal >= float(t)


def _op_reputation_social_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return prot.reputation.social >= float(t)


def _op_reputation_social_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return prot.reputation.social <= float(t)


def _op_reputation_fulfillment_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return prot.reputation.fulfillment >= float(t)


def _op_criminal_record_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    # criminal_record is stored as negative-leaning (see ReputationVector docstring);
    # a "record" of magnitude N means the absolute value is >= N.
    return abs(prot.reputation.criminal_record) >= float(t)


def _op_criminal_record_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return abs(prot.reputation.criminal_record) <= float(t)


def _op_top_value(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _top_value(prot) == str(t)


def _op_risk_events_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _risk_event_count(world, prot) >= int(t)


def _op_peak_vitality_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    # peak_vitality is supplied separately (the engine doesn't persist it).
    # The caller threads it via LegacyAgent.evaluate's `peak_vitality` arg;
    # we read it off the prot via a sentinel attribute set by evaluate().
    return getattr(prot, "_legacy_peak_vitality", 0.0) >= float(t)


def _op_peak_vitality_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return getattr(prot, "_legacy_peak_vitality", 0.0) <= float(t)


def _op_distinct_locations_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Count distinct locations the protagonist has actually lived at.

    Reads ``Character.location_id_history`` (appended by TravelAgent on
    organic relocation and by the action_classifier ``_set_location``
    mutation on authored moves). This is the *structural* gate that
    replaces the the_globetrotter / world_traveler proxy on distinct
    occupations — a protagonist who held three job titles in Silverhill
    no longer earns a "traveler" ribbon. An empty history scores 0 so
    the criterion fails closed for protagonists that never moved.
    """
    return len(set(prot.location_id_history)) >= int(t)


# Emotion-arc operators — read the protagonist's final EmotionVector
# at death-time. The vector has already had its last decay applied
# during the death-tick, so values at this point represent the mood
# they died with.


# Psychological coping set — the StressAgent mental-break outputs.
# Duplicated here (intentionally, house style) rather than imported from
# coping_cascade_agent so the legacy read-projection stays decoupled from
# the agent layer. Crime's ``in_prison:<n>`` markers + authored flavor
# traits are excluded from these counts.
_PSYCH_COPING_SET: frozenset[str] = frozenset({"drunkard", "isolated", "workaholic"})


def _psych_coping_count(prot: Character) -> int:
    """Distinct psychological coping traits currently carried."""
    return len({t for t in prot.coping_traits if t in _PSYCH_COPING_SET})


def _op_coping_traits_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _psych_coping_count(prot) >= int(t)


def _op_coping_traits_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _psych_coping_count(prot) <= int(t)


def _op_has_coping_trait(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the named psychological coping trait is currently carried."""
    name = str(t)
    return name in _PSYCH_COPING_SET and name in set(prot.coping_traits)


def _op_shed_coping_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the protagonist has RECOVERED from at least ``t`` coping
    traits (the phoenix arc). Reads the append-only shed_coping_traits."""
    return len([s for s in prot.shed_coping_traits if s in _PSYCH_COPING_SET]) >= int(t)


def _op_shed_coping_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the protagonist recovered from at most ``t`` coping
    traits. Paired with coping_traits_max: 0 to assert 'never broke at
    all' (vs. broke-then-recovered, which leaves shed entries)."""
    return len([s for s in prot.shed_coping_traits if s in _PSYCH_COPING_SET]) <= int(t)


def _unexposed_secret_count(world: WorldState, subject_id: str) -> int:
    return sum(
        1 for s in world.secrets
        if s.subject_id == subject_id and not s.exposed
    )


def _exposed_secret_count(world: WorldState, subject_id: str) -> int:
    return sum(
        1 for s in world.secrets
        if s.subject_id == subject_id and s.exposed
    )


def _op_secrets_buried_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _unexposed_secret_count(world, prot.id) >= int(t)


def _op_secrets_buried_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _unexposed_secret_count(world, prot.id) <= int(t)


def _op_secret_exposed_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _exposed_secret_count(world, prot.id) >= int(t)


def _op_secret_exposed_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return _exposed_secret_count(world, prot.id) <= int(t)


def _op_hooks_against_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Live hooks currently held over the protagonist."""
    return sum(1 for h in world.hooks if h.target_id == prot.id) >= int(t)


def _op_aspirations_achieved_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    return sum(1 for a in prot.aspirations if a.achieved) >= int(t)


def _op_milestones_completed_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Total aspiration milestones reached across all of the protagonist's
    aspirations (the cumulative 'kept reaching for the next rung' count)."""
    return sum(len(a.milestones_completed) for a in prot.aspirations) >= int(t)


def _op_lineage_notability_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the protagonist descends from a notable historical figure
    with at least ``t`` notability. Zero when there's no prehistory."""
    h = world.world_history
    return h is not None and h.lineage_notability >= float(t)


def _op_lineage_notability_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the protagonist's lineage notability is at or below ``t``
    (humble origins when t == 0). No prehistory reads as 0.0."""
    h = world.world_history
    notability = h.lineage_notability if h is not None else 0.0
    return notability <= float(t)


def _habituation_op(axis: str):
    """Build a habituation-count threshold operator for one behavioral
    axis. Reads the deeds ledger (what the protagonist actually DID),
    independent of karma/intent."""
    def _op(world: WorldState, prot: Character, t: float | int | str) -> bool:
        return prot.habituation.get(axis, 0) >= int(t)
    return _op


def _op_dominant_behavior(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the protagonist's most-practiced behavior equals ``t``."""
    from aetherweave.agents.habituation_agent import dominant_habituation
    axis, count = dominant_habituation(prot.habituation)
    return axis == str(t) and count > 0


def _op_dominant_register(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the voice that ruled the protagonist's inner life the most
    years belongs to register ``t`` (driven/anxious/wild/warm/withdrawn/
    rooted/haunted)."""
    from aetherweave.agents.inner_voice import dominant_psyche_register
    return dominant_psyche_register(prot.psyche) == str(t)


def _inner_conflict_count(world: WorldState) -> int:
    return sum(1 for ev in world.event_log if "inner_reckoning" in ev.tags)


def _op_inner_conflict_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Lifetime count of inner-reckoning events (years the protagonist was
    pulled hard in two directions at once)."""
    return _inner_conflict_count(world) >= int(t)


def _op_inner_conflict_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """At most ``t`` inner reckonings — a settled inner life."""
    return _inner_conflict_count(world) <= int(t)


def _op_clocks_faced_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Lifetime count of clocks that crossed into critical (deadlines the
    protagonist felt bearing down on them)."""
    return sum(1 for e in world.event_log if "clock_critical" in e.tags) >= int(t)


def _npc_read_best(world: WorldState) -> tuple[float, float | None]:
    """The best-informed witness: returns (their confidence, the mean
    absolute gap between their read and the protagonist's observable truth).
    (0.0, None) when nobody holds a read. Deterministic tie-break."""
    from aetherweave.agents.npc_cognition import (
        READ_AXES,
        living_read_edges,
        objective_character,
    )
    truth = objective_character(world.protagonist())
    candidates = []
    for npc_id, rel in living_read_edges(world):
        gap = sum(abs(rel.read.get(ax, 0.5) - truth[ax]) for ax in READ_AXES) / len(READ_AXES)
        candidates.append((rel.read_confidence, -gap, npc_id, gap))
    if not candidates:
        return (0.0, None)
    best = max(candidates)
    return (best[0], best[3])


def _perception_flattery(world: WorldState) -> float:
    """How much MORE favorably the room reads the protagonist than the truth
    warrants, averaged across axes (danger inverted). Positive = flattered;
    negative = judged more harshly than deserved. 0 when no reads exist."""
    from aetherweave.agents.npc_cognition import consensus_read, objective_character
    cons = consensus_read(world)
    if cons is None:
        return 0.0
    truth = objective_character(world.protagonist())
    return (
        (cons["warmth"] - truth["warmth"])
        + (cons["standing"] - truth["standing"])
        + (cons["reliability"] - truth["reliability"])
        + (truth["danger"] - cons["danger"])
    ) / 4.0


def _op_read_divergence_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """The room's consensus read sits at least ``t`` away from the truth —
    they died widely misjudged."""
    from aetherweave.agents.npc_cognition import read_divergence
    return read_divergence(world) >= float(t)


def _op_peak_read_confidence_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """At least one witness knew the protagonist with confidence >= ``t``."""
    return _npc_read_best(world)[0] >= float(t)


def _op_closest_read_gap_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """The best-informed witness's read sits within ``t`` of the truth — the
    person who knew them best saw them accurately."""
    _conf, gap = _npc_read_best(world)
    return gap is not None and gap <= float(t)


def _op_perception_flattery_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """The room reads the protagonist at least ``t`` more favorably than the
    truth — they worked the room."""
    return _perception_flattery(world) >= float(t)


def _op_self_fog_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Final Fog-of-Self scalar at death is at or above ``t`` — died not
    knowing who they had become (the gap between self-image and truth)."""
    from aetherweave.agents.fog_of_self import compute_self_fog
    return compute_self_fog(prot) >= float(t)


def _op_self_fog_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Final Fog-of-Self scalar at death is at or below ``t`` — died
    clear-eyed, their self-image faithful to the truth ledgers."""
    from aetherweave.agents.fog_of_self import compute_self_fog
    return compute_self_fog(prot) <= float(t)


def _op_has_quality(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the protagonist holds the named QBN quality (level >= 1)."""
    return prot.qualities.get(str(t), 0) >= 1


def _op_quality_count_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the protagonist holds at least ``t`` DISTINCT qualities
    (each at level >= 1) — a measure of how far down storylet arcs they
    travelled."""
    return sum(1 for v in prot.qualities.values() if v >= 1) >= int(t)


def _op_dominant_emotion_at_death(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the dominant axis at death equals ``t`` (case-insensitive).

    Returns False when the vector is fully zero (dominant() == 'neutral'),
    so ribbons that gate on a specific emotion never trigger on the
    emotionally-flat default-state protagonist.
    """
    axis, intensity = prot.emotions.dominant()
    return axis.lower() == str(t).lower() and intensity > 0.0


def _op_emotion_total_max(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the L1-sum across all 7 emotion axes at death is at
    or below ``t``. Used by the 'serene_anchor' style ribbon — quietly
    even people end life with low total intensity."""
    return prot.emotions.total_intensity() <= float(t)


def _op_emotion_total_min(world: WorldState, prot: Character, t: float | int | str) -> bool:
    """Pass when the L1-sum across all 7 emotion axes is at or above
    ``t`` at death. Used by the 'emotional rollercoaster' ribbon."""
    return prot.emotions.total_intensity() >= float(t)


_OPERATORS: dict[str, _OperatorFn] = {
    "final_age_min": _op_final_age_min,
    "final_age_max": _op_final_age_max,
    "career_events_min": _op_career_events_min,
    "distinct_occupations_min": _op_distinct_occupations_min,
    "career_pivots_min": _op_career_pivots_min,
    "chronic_conditions_max": _op_chronic_conditions_max,
    "chronic_conditions_min": _op_chronic_conditions_min,
    "children_min": _op_children_min,
    "children_max": _op_children_max,
    "marriage_years_min": _op_marriage_years_min,
    "marriage_years_max": _op_marriage_years_max,
    "reputation_legal_min": _op_reputation_legal_min,
    "reputation_social_min": _op_reputation_social_min,
    "reputation_social_max": _op_reputation_social_max,
    "reputation_fulfillment_min": _op_reputation_fulfillment_min,
    "criminal_record_min": _op_criminal_record_min,
    "criminal_record_max": _op_criminal_record_max,
    "top_value": _op_top_value,
    "risk_events_min": _op_risk_events_min,
    "peak_vitality_min": _op_peak_vitality_min,
    "peak_vitality_max": _op_peak_vitality_max,
    "distinct_locations_min": _op_distinct_locations_min,
    "dominant_emotion_at_death": _op_dominant_emotion_at_death,
    "emotion_total_max": _op_emotion_total_max,
    "emotion_total_min": _op_emotion_total_min,
    "coping_traits_min": _op_coping_traits_min,
    "coping_traits_max": _op_coping_traits_max,
    "has_coping_trait": _op_has_coping_trait,
    "shed_coping_min": _op_shed_coping_min,
    "shed_coping_max": _op_shed_coping_max,
    "secrets_buried_min": _op_secrets_buried_min,
    "secrets_buried_max": _op_secrets_buried_max,
    "secret_exposed_min": _op_secret_exposed_min,
    "secret_exposed_max": _op_secret_exposed_max,
    "hooks_against_min": _op_hooks_against_min,
    "aspirations_achieved_min": _op_aspirations_achieved_min,
    "milestones_completed_min": _op_milestones_completed_min,
    "lineage_notability_min": _op_lineage_notability_min,
    "lineage_notability_max": _op_lineage_notability_max,
    "cruelty_min": _habituation_op("cruelty"),
    "kindness_min": _habituation_op("kindness"),
    "violence_min": _habituation_op("violence"),
    "deceit_min": _habituation_op("deceit"),
    "courage_min": _habituation_op("courage"),
    "diligence_min": _habituation_op("diligence"),
    "indulgence_min": _habituation_op("indulgence"),
    "dominant_behavior": _op_dominant_behavior,
    "dominant_register": _op_dominant_register,
    "inner_conflict_min": _op_inner_conflict_min,
    "inner_conflict_max": _op_inner_conflict_max,
    "has_quality": _op_has_quality,
    "quality_count_min": _op_quality_count_min,
    "clocks_faced_min": _op_clocks_faced_min,
    "self_fog_min": _op_self_fog_min,
    "self_fog_max": _op_self_fog_max,
    "read_divergence_min": _op_read_divergence_min,
    "peak_read_confidence_min": _op_peak_read_confidence_min,
    "closest_read_gap_max": _op_closest_read_gap_max,
    "perception_flattery_min": _op_perception_flattery_min,
}


class LegacyAgent(AgentBase):
    """Postmortem-only agent — evaluates designer ribbons.

    Not registered on the per-year Director tick by design: ribbon
    evaluation is a postmortem read-only projection, not a per-year
    rule. The TUI postmortem screen instantiates a LegacyAgent and
    calls ``evaluate`` once.
    """

    name = "legacy"

    def __init__(self, catalog_path: Path | None = None) -> None:
        super().__init__()
        self._catalog: tuple[Ribbon, ...] = load_ribbon_catalog(catalog_path)

    @property
    def catalog(self) -> tuple[Ribbon, ...]:
        return self._catalog

    def evaluate(self, world: WorldState, peak_vitality: float = 0.0) -> list[Ribbon]:
        """Return every ribbon whose criteria all pass against the world.

        ``peak_vitality`` is threaded in because the engine doesn't
        persist it — the TUI tracks the running max each tick. We stash
        it on the protagonist via a sentinel attribute so the peak_*
        operators can read it without widening the Character model.
        """
        prot = world.protagonist()
        # Attach the transient peak so the peak_* operators can find it.
        # Pydantic strict + extra='forbid' makes this a side-channel via
        # object.__setattr__ — we restore the model state on the way out.
        had_attr = hasattr(prot, "_legacy_peak_vitality")
        prior = getattr(prot, "_legacy_peak_vitality", None)
        object.__setattr__(prot, "_legacy_peak_vitality", float(peak_vitality))
        try:
            earned: list[Ribbon] = []
            for ribbon in self._catalog:
                if self._ribbon_passes(world, prot, ribbon):
                    earned.append(ribbon)
            return earned
        finally:
            if had_attr:
                object.__setattr__(prot, "_legacy_peak_vitality", prior)
            else:
                # Cleanup the sentinel so the model stays Pydantic-clean
                # between evaluations.
                try:
                    object.__delattr__(prot, "_legacy_peak_vitality")
                except AttributeError:
                    pass

    @staticmethod
    def _ribbon_passes(world: WorldState, prot: Character, ribbon: Ribbon) -> bool:
        """All criteria must pass. Unknown criterion -> fail closed."""
        for key, threshold in ribbon.criteria.items():
            op = _OPERATORS.get(key)
            if op is None:
                return False
            if not op(world, prot, threshold):
                return False
        return True


__all__ = [
    "LegacyAgent",
    "Ribbon",
    "load_ribbon_catalog",
]
