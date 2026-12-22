"""SkillLadderAgent milestone-emission tests.

The agent used to tick skill levels silently, leaving aspirations like
"Master a Craft" / "Bestselling Author" / "Athletic Peak" stuck at 0
progress for the protagonist's entire life — they target
skill_milestone / creative_success / athletic_milestone tags that no
other agent emitted.

These tests pin the new contract:
* Crossing a level threshold (3 / 5 / 7 / 9) emits one Event with
  tags ["skill_milestone", skill_id, <domain>].
* Each (skill, threshold) pair fires AT MOST ONCE per life — the
  next tick at the same level does not re-emit.
* Domain mapping is correct: writing/painting/music/photography →
  creative_success; fitness/climbing → athletic_milestone;
  programming/research/chess → study_milestone.
* Generic skills (craft/cooking/gardening) emit skill_milestone
  only, no domain tag.
"""
from __future__ import annotations

from aetherweave.agents.skill_ladder_agent import SkillLadderAgent
from aetherweave.models import (
    Character,
    SkillProgress,
    TraitVector,
    WorldState,
)
from aetherweave.utils.rng import make_rng


def _solo_world(*, seed: int = 1, current_year: int = 2020) -> WorldState:
    prot = Character(
        id=f"prot_{seed}",
        name="Test",
        birth_year=current_year - 30,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot.id,
        characters={prot.id: prot},
    )


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def test_crossing_threshold_emits_milestone_event() -> None:
    ws = _solo_world(seed=1)
    prot = ws.protagonist()
    # Pre-seed the ladder so the agent doesn't try to roll fresh skills.
    # Set just under level 3 so the next tick will cross.
    prot.skills_ladder["writing"] = SkillProgress(
        skill="writing",
        level=2.95,
        ceiling=10.0,
        learning_rate=0.10,
    )
    agent = SkillLadderAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    milestones = [e for e in events if "skill_milestone" in e.tags]
    assert len(milestones) == 1
    ev = milestones[0]
    assert "writing" in ev.tags
    # writing is a creative skill — domain tag must land
    assert "creative_success" in ev.tags
    assert ev.category == "career"
    assert "level 3" in ev.title or "skill 3" in ev.title


def test_milestone_does_not_refire_at_same_level() -> None:
    ws = _solo_world(seed=2)
    prot = ws.protagonist()
    # Already at level 5.5 — crossing 3 and 5 happened in the past.
    # Set level just above 5 so a small increment doesn't cross any
    # remaining threshold; the tick should emit zero milestone events.
    prot.skills_ladder["craft"] = SkillProgress(
        skill="craft",
        level=5.5,
        ceiling=10.0,
        learning_rate=0.05,
    )
    agent = SkillLadderAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert [e for e in events if "skill_milestone" in e.tags] == []


def test_generic_skill_has_no_domain_tag() -> None:
    """craft is in the catalog but NOT in _SKILL_DOMAIN — it should emit
    a skill_milestone tag but no specialist domain tag.
    """
    ws = _solo_world(seed=3)
    prot = ws.protagonist()
    prot.skills_ladder["craft"] = SkillProgress(
        skill="craft",
        level=2.95,
        ceiling=10.0,
        learning_rate=0.10,
    )
    agent = SkillLadderAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    milestones = [e for e in events if "skill_milestone" in e.tags]
    assert len(milestones) == 1
    domain_tags = {"creative_success", "athletic_milestone", "study_milestone", "leadership"}
    assert not (set(milestones[0].tags) & domain_tags), (
        f"craft should not carry a specialist domain tag: {milestones[0].tags!r}"
    )


def test_athletic_skill_routes_to_athletic_milestone() -> None:
    ws = _solo_world(seed=4)
    prot = ws.protagonist()
    prot.skills_ladder["fitness"] = SkillProgress(
        skill="fitness",
        level=4.99,
        ceiling=10.0,
        learning_rate=0.10,
    )
    agent = SkillLadderAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    milestones = [e for e in events if "skill_milestone" in e.tags]
    assert len(milestones) == 1
    assert "athletic_milestone" in milestones[0].tags
    assert "fitness" in milestones[0].tags


def test_multiple_thresholds_in_one_tick_fire_separately() -> None:
    """A high learning-rate tick that jumps from below 3 to above 5
    must emit BOTH the level-3 and level-5 milestone events.
    """
    ws = _solo_world(seed=5)
    prot = ws.protagonist()
    prot.skills_ladder["programming"] = SkillProgress(
        skill="programming",
        level=2.5,
        ceiling=10.0,
        learning_rate=1.0,  # capped at 1.0 by the model; with intensity 1.0
                            # the tick jumps ~2.5 -> ~7.2, crossing 3/5/7.
    )
    agent = SkillLadderAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    milestones = [e for e in events if "skill_milestone" in e.tags]
    assert len(milestones) >= 2, f"expected multiple crossings, got {len(milestones)}"
    for m in milestones:
        assert "study_milestone" in m.tags  # programming → study domain
