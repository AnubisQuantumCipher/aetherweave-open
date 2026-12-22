"""EducationAgent unit tests.

Validates the age-driven schooling slice:
  - Ages 5..17 auto-attend each year and bump years_attended + the
    'general' skill_ladder slot.
  - At 18 the protagonist graduates Secondary and the college gate
    opens — high-conscientiousness enrolls deterministically, low-cons
    flips a 0.4 dice.
  - Graduation transitions emit a category='career' Event titled by
    the per-degree human-readable label ("Finished high school",
    "Earned a Bachelor's degree", "Completed graduate school")
    with valence 0.5 in impacts.
  - Replaying the same seed twice produces byte-identical state and
    events.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.education_agent import EducationAgent
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector,
    birth_year: int = 2000,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Pupil",
        birth_year=birth_year,
        is_protagonist=True,
        traits=traits,
    )
    return WorldState(
        seed=seed,
        current_year=birth_year + _PRIMARY_START,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


_PRIMARY_START = 5


def test_auto_attended_ages_5_to_17_increment_years_attended() -> None:
    """A baseline child attends every year from 5 through 17 — 13 years
    total — and ends with a non-empty 'general' skill ladder slot.
    """
    ws = _solo_world(seed=11, traits=TraitVector())
    agent = EducationAgent()
    birth = ws.protagonist().birth_year
    for age in range(_PRIMARY_START, 18):
        year = birth + age
        agent.tick(ws, year, _rng_factory(ws, year))
    prot = ws.protagonist()
    # 5..17 inclusive = 13 attended years.
    assert prot.education_record.years_attended == 13
    assert "general" in prot.skills_ladder
    assert prot.skills_ladder["general"].level > 0.0


def test_college_gate_high_conscientiousness_enrolls() -> None:
    """conscientiousness > 0 deterministically enrolls; the college
    years (18..21) count toward years_attended, and the Bachelor
    degree fires at age 22.
    """
    ws = _solo_world(seed=21, traits=TraitVector(conscientiousness=2.0))
    agent = EducationAgent()
    birth = ws.protagonist().birth_year
    bachelor_event: Event | None = None
    for age in range(_PRIMARY_START, 23):
        year = birth + age
        emitted = agent.tick(ws, year, _rng_factory(ws, year))
        for ev in emitted:
            if ev.title == "Earned a Bachelor's degree":
                bachelor_event = ev
    prot = ws.protagonist()
    # 5..21 inclusive = 17 attended years (4 of them college). High-cons
    # also enters grad at age 22, so the final tick adds one more year.
    assert prot.education_record.years_attended == 18
    assert prot.education_record.highest_degree == "Bachelor"
    assert bachelor_event is not None
    assert bachelor_event.category == "career"
    assert bachelor_event.impacts["valence"] == 0.5


def test_college_gate_low_conscientiousness_can_skip() -> None:
    """With conscientiousness <= 0 the agent rolls a 0.4 dice; over a
    range of seeds at least one skips college and ends at the Secondary
    degree only.
    """
    skipped_at_least_once = False
    for seed in range(20):
        ws = _solo_world(seed=seed, traits=TraitVector(conscientiousness=-1.0))
        agent = EducationAgent()
        birth = ws.protagonist().birth_year
        for age in range(_PRIMARY_START, 23):
            year = birth + age
            agent.tick(ws, year, _rng_factory(ws, year))
        if ws.protagonist().education_record.highest_degree == "Secondary":
            skipped_at_least_once = True
            break
    assert skipped_at_least_once


def test_secondary_graduation_emits_event() -> None:
    """The Secondary graduation event fires the year the protagonist
    turns 18 regardless of college decision, with the canonical title.
    """
    ws = _solo_world(seed=33, traits=TraitVector(conscientiousness=-2.0))
    agent = EducationAgent()
    birth = ws.protagonist().birth_year
    secondary_event: Event | None = None
    for age in range(_PRIMARY_START, 19):
        year = birth + age
        emitted = agent.tick(ws, year, _rng_factory(ws, year))
        for ev in emitted:
            if ev.title == "Finished high school":
                secondary_event = ev
    assert secondary_event is not None
    assert secondary_event.year == birth + 18
    assert secondary_event.category == "career"
    assert "education" in secondary_event.tags
    assert "graduation" in secondary_event.tags


def test_determinism_with_same_seed() -> None:
    """Two runs with the same seed + trait sheet must produce the same
    final education_record and the same sequence of emitted event
    titles.
    """
    def run(seed: int) -> tuple[int, str, tuple[str, ...]]:
        ws = _solo_world(seed=seed, traits=TraitVector(conscientiousness=-0.5))
        agent = EducationAgent()
        birth = ws.protagonist().birth_year
        titles: list[str] = []
        for age in range(_PRIMARY_START, 27):
            year = birth + age
            emitted = agent.tick(ws, year, _rng_factory(ws, year))
            titles.extend(ev.title for ev in emitted)
        ed = ws.protagonist().education_record
        return (ed.years_attended, ed.highest_degree, tuple(titles))

    assert run(77) == run(77)
    # Different seed should not be guaranteed to differ on its own, but
    # confirm the helper is at least exercising the RNG branch.
    a = run(77)
    b = run(78)
    # Either the title sequence or the years_attended must differ
    # somewhere across these two seeds in a low-cons regime — otherwise
    # the RNG isn't being consulted at all.
    assert a != b
