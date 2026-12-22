"""EducationAgent — schooling progression through degree stages.

Phase B adds an explicit education slice. Ages 5-18 the protagonist is
auto-enrolled (primary/secondary, no consent gate). At 18 a college gate
opens; conscientious people opt in deterministically, low-cons people
get a 0.4 dice. At 22 a grad-school gate opens, conditioned on having
finished college. Each enrolled year increments
``education_record.years_attended`` and bumps
``skills_ladder['general'].level`` by a small constant. Graduation
transitions (secondary, college, grad) emit an Event with the
"Graduated <degree>" title.

Determinism: every random draw goes through ``rng_factory("education")``
so a replay at the same seed lands on the same college/grad decisions
in the same years.

Rules-only. No LLM. No data catalog. Pure functions on Character /
WorldState — touches only ``education_record`` and the ``general`` slot
of ``skills_ladder``.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Character, Event, SkillProgress, WorldState

# Age windows for each phase. Inclusive lower, exclusive upper so a
# single integer age maps to exactly one phase.
_PRIMARY_START = 5
_SECONDARY_END = 18      # graduates "Secondary" at the start of age 18
_COLLEGE_END = 22        # graduates "Bachelor" at the start of age 22
_GRAD_END = 26           # graduates "Graduate" at the start of age 26

# Probability that a low-conscientiousness protagonist still chooses to
# enroll in college. Trait threshold gates the deterministic path; the
# RNG only fires when conscientiousness <= 0.0.
_COLLEGE_LOW_CONS_PROB = 0.4

# Skill bump per attended year. Tiny — a full secondary + college run
# (18 years) totals 0.36, which keeps the general slot well below ceiling.
_SKILL_BUMP_PER_YEAR = 0.02
_GENERAL_SKILL = "general"

# Degree labels, in monotone order. The order matters: once
# highest_degree advances, we never re-emit a lower one even if a
# weirdly-shaped replay revisits the threshold.
_DEGREE_SECONDARY = "Secondary"
_DEGREE_BACHELOR = "Bachelor"
_DEGREE_GRADUATE = "Graduate"
_DEGREE_RANK: dict[str, int] = {
    "": 0,
    _DEGREE_SECONDARY: 1,
    _DEGREE_BACHELOR: 2,
    _DEGREE_GRADUATE: 3,
}

# Human-readable event titles per degree. Plain f"Graduated {degree}" produced
# the awkward "Graduated Graduate" / "Graduated Bachelor" titles the playtest
# screenshot caught — read more naturally as event headlines.
_GRADUATION_TITLE: dict[str, str] = {
    _DEGREE_SECONDARY: "Finished high school",
    _DEGREE_BACHELOR:  "Earned a Bachelor's degree",
    _DEGREE_GRADUATE:  "Completed graduate school",
}
_GRADUATION_DESCRIPTION: dict[str, str] = {
    _DEGREE_SECONDARY: "{name} walks across the secondary-school stage at {age}.",
    _DEGREE_BACHELOR:  "{name} earns a Bachelor's degree at {age}.",
    _DEGREE_GRADUATE:  "{name} completes graduate school at {age}.",
}


def education_focus_allowed(world: WorldState, year: int) -> bool:
    """Only documented adult learning windows, and only a free life."""
    from aetherweave.simulation.life_context import derive_life_context
    prot = world.protagonist()
    age = year - prot.birth_year
    if derive_life_context(world).status not in {"free", "unemployed"}:
        return False
    ed = prot.education_record
    if 18 <= age < 22:
        return True
    if 22 <= age < 26:
        return (_degree_rank(ed.highest_degree) >= _DEGREE_RANK[_DEGREE_BACHELOR]
                or (age == 22 and (ed.college_years == 4 or
                    (ed.college_years is None and ed.years_attended >= 17))
                    and ed.college_enrolled is not False))
    return False


class EducationAgent(AgentBase):
    """Owns education decisions, persisted directly in EducationRecord."""

    name = "education"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        age = year - prot.birth_year
        rng = rng_factory("education")

        events: list[Event] = []
        ed = prot.education_record
        restricted = False
        if world.schema_version >= 2:
            from aetherweave.simulation.life_context import derive_life_context
            restricted = derive_life_context(world).status in {"incarcerated", "hospitalized", "deceased"}
        # Legacy saves lack enrollment counters. Recover only the attendance
        # supported by their recorded schooling; never invent missing years.
        if ed.college_years is None:
            ed.college_years = min(4, max(0, ed.years_attended - 13))
        if ed.graduate_years is None:
            ed.graduate_years = min(4, max(0, ed.years_attended - 17))

        # Phase 1: primary + secondary, ages 5..17. Auto-attended.
        if _PRIMARY_START <= age < _SECONDARY_END:
            if not restricted:
                _attend_year(prot)
            return events

        # Phase 2: graduation transitions fire at the START of the year
        # the protagonist turns the threshold age. Each emits at most
        # once because _record_degree is rank-gated.
        if age == _SECONDARY_END and (world.schema_version < 2 or ed.years_attended >= 13):
            ev = _record_degree(prot, year, _DEGREE_SECONDARY)
            if ev is not None:
                events.append(ev)

        # Explicit annual plans, if eligible, override enrollment for
        # that window; missing attendance can never manufacture a degree.
        focus = getattr(world, "_annual_focus", "")
        explicit = focus in {"education_study", "education_work"} and education_focus_allowed(world, year)
        # Phase 3: college window, ages 18..21. Open iff choice, trait OR dice.
        if not restricted and _SECONDARY_END <= age < _COLLEGE_END:
            if explicit:
                ed.college_enrolled = focus == "education_study"
            if self._wants_college(prot, rng):
                _attend_year(prot)
                ed.college_years = min(4, ed.college_years + 1)
                if explicit and focus == "education_study":
                    world._adult_study_attended = True

        # Phase 4: college graduation at age 22.
        if age == _COLLEGE_END and ed.college_years == 4 and ed.college_enrolled is not False:
            ev = _record_degree(prot, year, _DEGREE_BACHELOR)
            if ev is not None:
                events.append(ev)

        # Phase 5: grad window, ages 22..25. Gated on prior college AND
        # conscientiousness — the bar is higher than for undergrad.
        if not restricted and _COLLEGE_END <= age < _GRAD_END:
            if explicit and _degree_rank(ed.highest_degree) >= _DEGREE_RANK[_DEGREE_BACHELOR]:
                ed.graduate_enrolled = focus == "education_study"
            if self._wants_grad(prot, rng):
                _attend_year(prot)
                ed.graduate_years = min(4, ed.graduate_years + 1)
                if explicit and focus == "education_study":
                    world._adult_study_attended = True

        # Phase 6: grad graduation at age 26.
        if (age == _GRAD_END and ed.graduate_years == 4
                and ed.graduate_enrolled is not False
                and _degree_rank(ed.highest_degree) >= _DEGREE_RANK[_DEGREE_BACHELOR]):
            ev = _record_degree(prot, year, _DEGREE_GRADUATE)
            if ev is not None:
                events.append(ev)

        return events

    def _wants_college(self, prot: Character, rng) -> bool:
        """Memoized college decision for this protagonist.

        High-conscientiousness (> 0.0) deterministically enrolls. Below
        that, a single RNG draw is consulted once and cached.
        """
        ed = prot.education_record
        cached = ed.college_enrolled
        if cached is not None:
            return cached
        if ed.college_years > 0 or prot.traits.conscientiousness > 0.0:
            decision = True
        else:
            decision = rng.random() < _COLLEGE_LOW_CONS_PROB
        ed.college_enrolled = decision
        return decision

    def _wants_grad(self, prot: Character, rng) -> bool:
        """Memoized grad-school decision.

        Requires both a finished college degree AND conscientiousness >
        0.0. There's no low-cons RNG path for grad school: the
        opportunity cost is higher and we keep the gate clean.
        """
        ed = prot.education_record
        finished_college = _degree_rank(prot.education_record.highest_degree) >= _DEGREE_RANK[_DEGREE_BACHELOR]
        if not finished_college:
            # A legacy or malformed positive enrollment cannot bypass the
            # actual prerequisite. Preserve prior records, not false credit.
            ed.graduate_enrolled = False
            return False
        cached = ed.graduate_enrolled
        if cached is not None:
            return cached
        if (ed.graduate_years > 0 or prot.traits.conscientiousness > 0.0):
            decision = True
        else:
            decision = False
            # Burn an RNG draw anyway so subsequent draws stay aligned
            # with the seed schedule a college-path replay would see.
            rng.random()
        ed.graduate_enrolled = decision
        return decision


def _attend_year(prot: Character) -> None:
    """Increment years_attended and bump the general skill ladder.

    Both surfaces — ``education_record.years_attended`` and
    ``skills_ladder['general'].level`` — are clamped via Pydantic
    validators on assignment. We pre-clamp the skill update so a long
    tail of attended years saturates at the ceiling rather than failing
    validation.
    """
    ed = prot.education_record
    if ed.years_attended < 25:
        ed.years_attended += 1

    ladder = prot.skills_ladder
    slot = ladder.get(_GENERAL_SKILL)
    if slot is None:
        slot = SkillProgress(skill=_GENERAL_SKILL, level=_SKILL_BUMP_PER_YEAR)
        ladder[_GENERAL_SKILL] = slot
    else:
        new_level = min(slot.ceiling, slot.level + _SKILL_BUMP_PER_YEAR)
        slot.level = new_level


def _record_degree(prot: Character, year: int, degree: str) -> Event | None:
    """Promote highest_degree if the candidate outranks the current one
    and return a Graduation event. Returns None on a no-op promotion.
    """
    current_rank = _degree_rank(prot.education_record.highest_degree)
    candidate_rank = _DEGREE_RANK[degree]
    if candidate_rank <= current_rank:
        return None
    prot.education_record.highest_degree = degree
    title = _GRADUATION_TITLE.get(degree, f"Graduated {degree}")
    desc_template = _GRADUATION_DESCRIPTION.get(
        degree,
        "{name} graduates with a {degree} degree at {age}.",
    )
    return Event(
        year=year,
        category="career",
        title=title,
        description=desc_template.format(
            name=prot.name,
            degree=degree,
            age=year - prot.birth_year,
        ),
        impacts={"valence": 0.5},
        tags=["education", "graduation", degree.lower()], involved=[prot.id], origin="agent:education",
    )


def _degree_rank(degree: str) -> int:
    """Rank a possibly-unknown degree label; unknown labels rank as 0
    so a future degree taxonomy never silently blocks a graduation.
    """
    return _DEGREE_RANK.get(degree, 0)


__all__ = ["EducationAgent"]
