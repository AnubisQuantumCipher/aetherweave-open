"""MentorAgent unit tests.

Validates:
  - Tags a single high-trust adult mentor edge when conditions allow.
  - Skill ladder grows visibly faster with a mentor than without.
  - Coaching-session events fire occasionally (probabilistic, wide horizon).
  - Once tagged, a second tick cannot tag a second mentor (no double-mentor).
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.mentor_agent import MentorAgent
from aetherweave.models import (
    Character,
    Relationship,
    SkillProgress,
    TraitVector,
    WorldState,
)
from aetherweave.utils.rng import make_rng

_MENTOR_KIND = "mentor_tagged"


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _build_world(
    seed: int,
    *,
    current_year: int = 2000,
    prot_birth_year: int = 1980,
    skills: dict[str, SkillProgress] | None = None,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=prot_birth_year,
        is_protagonist=True,
        traits=TraitVector(),
        skills_ladder=skills or {},
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _attach_npc(
    ws: WorldState,
    *,
    npc_id: str,
    name: str,
    birth_year: int,
    trust: float,
    salience: float = 2.5,
    last_interact_year: int | None = None,
) -> Character:
    """Create an NPC and a protagonist->NPC edge with the given trust."""
    npc = Character(
        id=npc_id,
        name=name,
        birth_year=birth_year,
        traits=TraitVector(),
    )
    ws.characters[npc_id] = npc
    ws.graph.upsert(Relationship(
        from_id=ws.protagonist_id,
        to_id=npc_id,
        affection=20.0,
        trust=trust,
        salience=salience,
        last_interact_year=last_interact_year if last_interact_year is not None else ws.current_year - 1,
    ))
    return npc


def _has_mentor_tag(ws: WorldState, mentor_id: str) -> bool:
    rel = ws.graph.get(ws.protagonist_id, mentor_id)
    if rel is None:
        return False
    return any(h.get("kind") == _MENTOR_KIND for h in rel.history)


def test_tags_single_mentor_when_conditions_met() -> None:
    """Highest-trust adult NPC on a salient edge becomes the mentor."""
    ws = _build_world(seed=1)
    _attach_npc(ws, npc_id="acquaintance", name="Sam", birth_year=1975, trust=40.0)
    _attach_npc(ws, npc_id="mentor_candidate", name="Mira", birth_year=1960, trust=85.0)
    _attach_npc(ws, npc_id="too_young", name="Theo", birth_year=1990, trust=99.0)  # age 10 → ineligible

    agent = MentorAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    assert _has_mentor_tag(ws, "mentor_candidate")
    assert not _has_mentor_tag(ws, "acquaintance")
    assert not _has_mentor_tag(ws, "too_young")


def test_skills_grow_faster_with_mentor_present() -> None:
    """A protagonist with a mentor accumulates more ladder progress than one
    without across the same number of ticks."""
    skills_with = {"writing": SkillProgress(skill="writing", level=2.0)}
    skills_without = {"writing": SkillProgress(skill="writing", level=2.0)}

    ws_mentored = _build_world(seed=10, skills=skills_with)
    _attach_npc(ws_mentored, npc_id="mentor", name="Coach", birth_year=1955, trust=90.0)

    ws_solo = _build_world(seed=10, skills=skills_without)
    # Solo world has no NPCs → no mentor possible.

    agent_a = MentorAgent()
    agent_b = MentorAgent()
    ticks = 20
    for offset in range(ticks):
        year = ws_mentored.current_year + offset
        agent_a.tick(ws_mentored, year, _rng_factory(ws_mentored, year))
        agent_b.tick(ws_solo, year, _rng_factory(ws_solo, year))

    mentored_level = ws_mentored.protagonist().skills_ladder["writing"].level
    solo_level = ws_solo.protagonist().skills_ladder["writing"].level
    assert mentored_level > solo_level
    assert mentored_level >= 2.0 + 0.05 * ticks - 1e-9


def test_skill_growth_respects_ceiling() -> None:
    """Mentor bumps must not push a skill past its ceiling."""
    ws = _build_world(seed=11, skills={"piano": SkillProgress(skill="piano", level=9.95, ceiling=10.0)})
    _attach_npc(ws, npc_id="maestro", name="Maestro", birth_year=1950, trust=92.0)
    agent = MentorAgent()
    for offset in range(10):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    assert ws.protagonist().skills_ladder["piano"].level == 10.0


def test_coaching_event_emitted_occasionally() -> None:
    """Across a long horizon, the 10% per-tick probability should produce at
    least one coaching event for a stable mentor pairing."""
    ws = _build_world(seed=7)
    _attach_npc(ws, npc_id="mentor", name="Iris", birth_year=1955, trust=88.0)
    agent = MentorAgent()
    coaching_events: list[str] = []
    for offset in range(50):
        year = ws.current_year + offset
        emitted = agent.tick(ws, year, _rng_factory(ws, year))
        for ev in emitted:
            if "mentor" in ev.tags:
                coaching_events.append(ev.title)
    assert coaching_events, "expected at least one coaching event across 50 ticks at p=0.10"
    assert all(ev.startswith("Coaching session with") for ev in coaching_events)


def test_no_double_mentor() -> None:
    """Once a mentor is tagged, even a later edge with strictly higher trust
    cannot become a second mentor."""
    ws = _build_world(seed=3)
    _attach_npc(ws, npc_id="first_mentor", name="First", birth_year=1960, trust=70.0)

    agent = MentorAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert _has_mentor_tag(ws, "first_mentor")

    _attach_npc(
        ws,
        npc_id="rival",
        name="Rival",
        birth_year=1955,
        trust=99.0,
        last_interact_year=ws.current_year,
    )
    next_year = ws.current_year + 1
    agent.tick(ws, next_year, _rng_factory(ws, next_year))

    assert _has_mentor_tag(ws, "first_mentor")
    assert not _has_mentor_tag(ws, "rival")

    rel = ws.graph.get(ws.protagonist_id, "first_mentor")
    assert rel is not None
    mentor_entries = [h for h in rel.history if h.get("kind") == _MENTOR_KIND]
    assert len(mentor_entries) == 1
