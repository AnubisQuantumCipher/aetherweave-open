"""AspirationsAgent unit tests.

Covers the four behaviors called out in Phase B audit notes:
  - At age 16 exactly three aspirations are assigned (top-N by trait match).
  - Progress increments when matching-tag events show up in the event log.
  - Achievement at progress==1.0 emits a celebration Event with positive
    impacts (mental_stability uplift) — our "valence > 0" proxy since
    Event has no explicit valence field.
  - The YAML catalog loads, validates, and contains at least 12 entries.
"""
from __future__ import annotations

from aetherweave.agents.aspirations_agent import (
    AspirationsAgent,
    load_aspirations_catalog,
)
from aetherweave.agents.base import RngFactory
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(
    seed: int,
    *,
    traits: TraitVector,
    birth_year: int = 1980,
    current_year: int = 1996,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=traits,
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _emit(ws: WorldState, year: int, tag: str) -> None:
    ws.event_log.append(Event(
        year=year,
        category="social",
        title=f"Match {tag} {year}",
        description="synthetic",
        tags=[tag],
    ))


def test_catalog_loads_with_at_least_twelve_entries() -> None:
    catalog = load_aspirations_catalog()
    assert len(catalog) >= 12
    # Every id is unique (already enforced on load) and every template
    # carries the audit-required fields.
    ids = {t.id for t in catalog}
    assert len(ids) == len(catalog)
    for tpl in catalog:
        assert tpl.title
        assert tpl.target_tag
        assert tpl.required_count > 0
        assert tpl.trait_match


def test_three_aspirations_assigned_at_age_sixteen() -> None:
    """birth_year=1980, current_year=1996 → age 16. Slot must fill with 3."""
    ws = _solo_world(
        seed=11,
        traits=TraitVector(conscientiousness=2.0, ambition=1.5),
    )
    agent = AspirationsAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    prot = ws.protagonist()
    assert len(prot.aspirations) == 3
    # All start fresh.
    for asp in prot.aspirations:
        assert asp.progress == 0.0
        assert asp.achieved is False


def test_age_sixteen_assignment_is_idempotent() -> None:
    """Re-running the tick at age 16 with a populated slot must not stack
    additional aspirations on top.
    """
    ws = _solo_world(seed=12, traits=TraitVector(openness=2.0))
    agent = AspirationsAgent()
    year = ws.current_year
    agent.tick(ws, year, _rng_factory(ws, year))
    agent.tick(ws, year, _rng_factory(ws, year))
    assert len(ws.protagonist().aspirations) == 3


def test_progress_increments_when_matching_tag_events_occur() -> None:
    """Emit enough matching-tag events to cross the first milestone; the
    progress bar should climb (milestone semantics — progress advances at
    milestone boundaries, not per event).
    """
    ws = _solo_world(seed=21, traits=TraitVector(extraversion=2.0))
    agent = AspirationsAgent()
    year = ws.current_year
    agent.tick(ws, year, _rng_factory(ws, year))
    prot = ws.protagonist()

    target = prot.aspirations[0]
    tpl = agent._templates_by_id[target.id]
    # Skill-floor aspirations would stall without skills; bypass for
    # this test by giving the protagonist the required skills if any.
    if tpl.required_skill_floor:
        for skill_name, floor in tpl.required_skill_floor.items():
            prot.skills[skill_name] = floor

    # Cross the first milestone's threshold and re-tick.
    prior = target.progress
    next_year = year + 1
    first_ms = tpl.milestones[0]
    for _ in range(first_ms.required_count):
        _emit(ws, next_year, first_ms.target_tag)
    agent.tick(ws, next_year, _rng_factory(ws, next_year))
    assert target.progress > prior
    assert first_ms.id in target.milestones_completed


def test_achievement_emits_celebration_event_with_positive_impact() -> None:
    """Saturate the event log with target_tag events so observed/required >= 1.
    The agent must flip achieved=True and emit a positive-impact event.
    """
    ws = _solo_world(seed=31, traits=TraitVector(extraversion=2.0))
    agent = AspirationsAgent()
    pick_year = ws.current_year
    agent.tick(ws, pick_year, _rng_factory(ws, pick_year))
    prot = ws.protagonist()

    target = prot.aspirations[0]
    tpl = agent._templates_by_id[target.id]
    if tpl.required_skill_floor:
        for skill_name, floor in tpl.required_skill_floor.items():
            prot.skills[skill_name] = floor

    # Overshoot required_count so the recount unambiguously hits 1.0.
    finish_year = pick_year + 1
    for _ in range(tpl.required_count + 1):
        _emit(ws, finish_year, tpl.target_tag)
    emitted = agent.tick(ws, finish_year, _rng_factory(ws, finish_year))

    assert target.achieved is True
    assert target.progress == 1.0
    celebrations = [ev for ev in emitted if "achievement" in ev.tags]
    assert len(celebrations) == 1
    ev = celebrations[0]
    assert ev.category == "social"
    assert ev.title.startswith("Achieved: ")
    # Valence proxy: positive net impact.
    assert sum(ev.impacts.values()) > 0


def test_achieved_aspiration_does_not_re_emit() -> None:
    """Once flipped, the agent must not emit a second achievement event
    for the same aspiration on the next tick.
    """
    ws = _solo_world(seed=41, traits=TraitVector(extraversion=2.0))
    agent = AspirationsAgent()
    year = ws.current_year
    agent.tick(ws, year, _rng_factory(ws, year))
    prot = ws.protagonist()
    target = prot.aspirations[0]
    tpl = agent._templates_by_id[target.id]
    if tpl.required_skill_floor:
        for skill_name, floor in tpl.required_skill_floor.items():
            prot.skills[skill_name] = floor

    for _ in range(tpl.required_count + 1):
        _emit(ws, year + 1, tpl.target_tag)
    agent.tick(ws, year + 1, _rng_factory(ws, year + 1))
    # Second pass at year+2 with no new matching events should be quiet.
    second = agent.tick(ws, year + 2, _rng_factory(ws, year + 2))
    assert not any(
        "achievement" in ev.tags and target.id in ev.tags for ev in second
    )


def test_assignment_is_deterministic_under_replay() -> None:
    """Two AspirationsAgent runs against worlds with the same seed and
    traits must pick the same three aspirations in the same order.
    """
    traits = TraitVector(curiosity=1.5, openness=1.4)
    ws_a = _solo_world(seed=99, traits=traits)
    ws_b = _solo_world(seed=99, traits=traits)
    agent_a = AspirationsAgent()
    agent_b = AspirationsAgent()
    year = ws_a.current_year
    agent_a.tick(ws_a, year, _rng_factory(ws_a, year))
    agent_b.tick(ws_b, year, _rng_factory(ws_b, year))
    ids_a = [a.id for a in ws_a.protagonist().aspirations]
    ids_b = [a.id for a in ws_b.protagonist().aspirations]
    assert ids_a == ids_b
