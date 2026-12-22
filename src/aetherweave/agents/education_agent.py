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


class EducationAgent(AgentBase):
    """Owns the per-year education slice.

    Per-instance state: ``_college_decision`` caches the college / grad
    enrollment choice for the protagonist so a multi-year run produces
    one consistent answer instead of redrawing each tick. Cleared
    implicitly by the agent never being reused across protagonists in
    practice (Director constructs one per simulation).
    """

    name = "education"

    def __init__(self, name: str | None = None) -> None:
        super().__init__(name)
        # Decision cache: protagonist id -> {"college": bool, "grad": bool}.
        # Keyed by id rather than a bare bool so a (very theoretical)
        # multi-protagonist reuse stays correct.
        self._college_decision: dict[str, bool] = {}
        self._grad_decision: dict[str, bool] = {}

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        age = year - prot.birth_year
        rng = rng_factory("education")

        events: list[Event] = []

        # Phase 1: primary + secondary, ages 5..17. Auto-attended.
        if _PRIMARY_START <= age < _SECONDARY_END:
            _attend_year(prot)
            return events

        # Phase 2: graduation transitions fire at the START of the year
        # the protagonist turns the threshold age. Each emits at most
        # once because _record_degree is rank-gated.
        if age == _SECONDARY_END:
            ev = _record_degree(prot, year, _DEGREE_SECONDARY)
            if ev is not None:
                events.append(ev)

        # Phase 3: college window, ages 18..21. Open iff trait OR dice.
        if _SECONDARY_END <= age < _COLLEGE_END:
            if self._wants_college(prot, rng):
                _attend_year(prot)

        # Phase 4: college graduation at age 22.
        if age == _COLLEGE_END and self._college_decision.get(prot.id, False):
            ev = _record_degree(prot, year, _DEGREE_BACHELOR)
            if ev is not None:
                events.append(ev)

        # Phase 5: grad window, ages 22..25. Gated on prior college AND
        # conscientiousness — the bar is higher than for undergrad.
        if _COLLEGE_END <= age < _GRAD_END:
            if self._wants_grad(prot, rng):
                _attend_year(prot)

        # Phase 6: grad graduation at age 26.
        if age == _GRAD_END and self._grad_decision.get(prot.id, False):
            ev = _record_degree(prot, year, _DEGREE_GRADUATE)
            if ev is not None:
                events.append(ev)

        return events

    def _wants_college(self, prot: Character, rng) -> bool:
        """Memoized college decision for this protagonist.

        High-conscientiousness (> 0.0) deterministically enrolls. Below
        that, a single RNG draw is consulted once and cached.
        """
        cached = self._college_decision.get(prot.id)
        if cached is not None:
            return cached
        if prot.traits.conscientiousness > 0.0:
            decision = True
        else:
            decision = rng.random() < _COLLEGE_LOW_CONS_PROB
        self._college_decision[prot.id] = decision
        return decision

    def _wants_grad(self, prot: Character, rng) -> bool:
        """Memoized grad-school decision.

        Requires both a finished college degree AND conscientiousness >
        0.0. There's no low-cons RNG path for grad school: the
        opportunity cost is higher and we keep the gate clean.
        """
        cached = self._grad_decision.get(prot.id)
        if cached is not None:
            return cached
        finished_college = _degree_rank(prot.education_record.highest_degree) >= _DEGREE_RANK[_DEGREE_BACHELOR]
        if finished_college and prot.traits.conscientiousness > 0.0:
            decision = True
        else:
            decision = False
            # Burn an RNG draw anyway so subsequent draws stay aligned
            # with the seed schedule a college-path replay would see.
            rng.random()
        self._grad_decision[prot.id] = decision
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
        tags=["education", "graduation", degree.lower()], origin="agent:education",
    )


def _degree_rank(degree: str) -> int:
    """Rank a possibly-unknown degree label; unknown labels rank as 0
    so a future degree taxonomy never silently blocks a graduation.
    """
    return _DEGREE_RANK.get(degree, 0)


__all__ = ["EducationAgent"]
