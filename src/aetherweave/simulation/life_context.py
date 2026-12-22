"""LifeContext — derived structural truth about the protagonist's tick.

Single source of truth read by every agent BEFORE emitting events. It
converts raw structured state (criminal_history, career, age, death,
health.chronic_conditions) into a coarse status enum, the vocabulary
of categories allowed to fire, and the set of agents that MUST
suppress themselves. Narrative faithfulness depends on every agent
honoring this verdict.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

from aetherweave.models import CrimeRecord, Event, WorldState

LifeStatus = Literal[
    "free",
    "incarcerated",
    "hospitalized",
    "retired",
    "unemployed",
    "deceased",
]

# A chronic condition with severity at or above this threshold places
# the protagonist in a hospitalized state — dating/travel/hobbies/
# cultural-event surfaces silence, while health/therapy/family/funeral
# remain active. The threshold matches the "severe condition" band in
# HealthState.effective_vitality (severity * 12 penalty per condition):
# 0.5 corresponds to a 6-point vitality hit per condition, which is
# the inflection where lifestyle alone can no longer compensate.
HOSPITALIZED_SEVERITY_THRESHOLD: float = 0.5


@dataclass(frozen=True)
class LifeContext:
    status: LifeStatus
    # Driving cause: conviction kind for incarcerated, chronic condition
    # name for hospitalized, "age" for retired, "death" for deceased.
    driving_cause: Optional[str]
    remaining_sentence_years: int
    active_conviction: Optional[CrimeRecord]
    sentence_year_of_term: int  # 1..N if incarcerated, else 0
    sentence_total_years: int
    allowed_event_categories: frozenset[str]
    suppressed_agents: frozenset[str]  # agent.name set — MUST return []
    income_must_be_zero: bool
    investment_growth_factor: float  # 0.0..1.0 multiplier on passive growth


def derive_life_context(world: WorldState) -> LifeContext:
    prot = world.protagonist()
    year = world.current_year

    # 1. DECEASED short-circuit — death overrides everything else.
    if prot.death_year is not None:
        return LifeContext(
            status="deceased",
            driving_cause="death",
            remaining_sentence_years=0,
            active_conviction=None,
            sentence_year_of_term=0,
            sentence_total_years=0,
            allowed_event_categories=frozenset(),
            suppressed_agents=frozenset(
                {
                    "career",
                    "finances",
                    "social",
                    "family",
                    "dating",
                    "wedding",
                    "funeral",
                    "grief",
                    "mentor",
                    "volunteer",
                    "cultural",
                    "hobbies",
                    "skill_ladder",
                    "travel",
                    "pets",
                    "religion",
                    "therapy",
                    "health_screening",
                    "substance",
                    "fame",
                    "aspirations",
                    "crime",
                    "pandemic",
                    "news",
                    "education",
                    "children_growth",
                    "career_catalog",
                    "achievement_notifier",
                }
            ),
            income_must_be_zero=True,
            investment_growth_factor=0.0,
        )

    # 2. INCARCERATED — pick the dominant caught conviction (longest
    # remaining sentence wins so the most severe loss of freedom drives
    # the narrative when sentences stack).
    active: Optional[CrimeRecord] = None
    longest_remaining = 0
    for cr in prot.criminal_history:
        if not cr.caught or cr.sentence_years <= 0:
            continue
        start = cr.year
        end = cr.year + cr.sentence_years
        if start <= year < end:
            remaining = end - year
            if remaining > longest_remaining:
                longest_remaining = remaining
                active = cr
    if active is not None:
        year_of_term = year - active.year + 1
        return LifeContext(
            status="incarcerated",
            driving_cause=active.kind,
            remaining_sentence_years=longest_remaining,
            active_conviction=active,
            sentence_year_of_term=year_of_term,
            sentence_total_years=active.sentence_years,
            allowed_event_categories=frozenset(
                {"chaos", "health", "social", "world"}
            ),
            suppressed_agents=frozenset(
                {
                    "career",
                    "finances",
                    # The family tick mutates state before returning family
                    # events. Skip it rather than silently dropping the record.
                    "family",
                    "wedding",
                    "dating",
                    "travel",
                    "cultural",
                    "volunteer",
                    "pets",
                    "hobbies",
                    "children_growth",
                    "career_catalog",
                } | ({"skill_ladder", "mentor", "funeral"} if world.schema_version >= 2 else set())
            ),
            income_must_be_zero=True,
            investment_growth_factor=0.0,  # asset freeze during incarceration
        )

    # 3. HOSPITALIZED — a chronic condition with severity >= the
    # hospitalized threshold dominates dating/travel/hobby surfaces but
    # leaves health/therapy/family/funeral active so the medical arc
    # can narrate. The worst condition (highest severity) drives
    # narration when several exist. Distinct from incarceration: the
    # protagonist can still earn (sick pay / disability) and assets
    # keep compounding, but freedom-of-movement surfaces silence.
    worst_chronic = None
    worst_severity = 0.0
    for cond in prot.health.chronic_conditions:
        if cond.severity >= HOSPITALIZED_SEVERITY_THRESHOLD and cond.severity > worst_severity:
            worst_severity = cond.severity
            worst_chronic = cond
    if worst_chronic is not None:
        return LifeContext(
            status="hospitalized",
            driving_cause=worst_chronic.name,
            remaining_sentence_years=0,
            active_conviction=None,
            sentence_year_of_term=0,
            sentence_total_years=0,
            allowed_event_categories=frozenset(
                {"health", "family", "social", "world", "chaos"}
            ),
            suppressed_agents=frozenset(
                {
                    "dating",
                    "travel",
                    "hobbies",
                    "cultural",
                } | ({"career", "career_catalog", "skill_ladder", "mentor", "funeral", "volunteer", "wedding"} if world.schema_version >= 2 else set())
            ),
            income_must_be_zero=False,  # disability / sick pay still flow
            investment_growth_factor=1.0,
        )

    # 4. RETIRED — age >= 67 with no current occupation.
    age = year - prot.birth_year
    if age >= 67 and prot.career.current_occupation is None:
        return LifeContext(
            status="retired",
            driving_cause="age",
            remaining_sentence_years=0,
            active_conviction=None,
            sentence_year_of_term=0,
            sentence_total_years=0,
            allowed_event_categories=frozenset(
                {"social", "family", "health", "world", "chaos", "decision"}
            ),
            suppressed_agents=frozenset({"career"}),
            income_must_be_zero=False,  # pension/investments allowed
            investment_growth_factor=1.0,
        )

    # 5. UNEMPLOYED — working-age, no occupation. Career agent CAN fire
    # so 'looking for work' / hire events still surface.
    if prot.career.current_occupation is None and age >= 18:
        return LifeContext(
            status="unemployed",
            driving_cause="no_job",
            remaining_sentence_years=0,
            active_conviction=None,
            sentence_year_of_term=0,
            sentence_total_years=0,
            allowed_event_categories=frozenset(
                {
                    "social",
                    "family",
                    "health",
                    "world",
                    "chaos",
                    "decision",
                    "career",
                }
            ),
            suppressed_agents=frozenset(),
            income_must_be_zero=True,
            investment_growth_factor=1.0,
        )

    # 6. FREE — the default.
    return LifeContext(
        status="free",
        driving_cause=None,
        remaining_sentence_years=0,
        active_conviction=None,
        sentence_year_of_term=0,
        sentence_total_years=0,
        allowed_event_categories=frozenset(
            {
                "career",
                "social",
                "family",
                "health",
                "world",
                "chaos",
                "decision",
            }
        ),
        suppressed_agents=frozenset(),
        income_must_be_zero=False,
        investment_growth_factor=1.0,
    )


def specialist_event_allowed(ctx: LifeContext, agent_name: str, event: Event) -> bool:
    """V2: preserve legitimate evidence outside curator eligibility.

    A confined protagonist can receive a previously earned credential, grieve,
    or notice a deadline. A retired protagonist can reach a skill milestone.
    These facts are not new career or travel opportunities. Other category
    conflicts abort the *entire* candidate turn rather than erasing evidence
    after the emitting specialist has already changed state.
    """
    if event.category in ctx.allowed_event_categories:
        return True
    if ctx.status == "deceased":
        return False
    if agent_name == "education" and event.category == "career":
        return "graduation" in event.tags
    if agent_name == "grief" and event.category == "family":
        return "grief" in event.tags
    if agent_name == "clock" and event.category == "decision":
        return "clock" in event.tags
    if agent_name == "inner_voice" and event.category == "decision":
        return "inner_reckoning" in event.tags
    if agent_name == "skill_ladder" and event.category == "career" and ctx.status == "retired":
        return True
    if agent_name == "pets" and event.category == "family":
        return "loss" in event.tags and "pet" in event.tags
    if agent_name == "children_growth" and event.category == "family":
        return True
    return False


__all__ = [
    "HOSPITALIZED_SEVERITY_THRESHOLD",
    "LifeContext",
    "LifeStatus",
    "derive_life_context",
    "specialist_event_allowed",
]
