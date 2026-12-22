"""Unit tests for aspiration MILESTONE TREES (synthesis #5).

Covers ordered milestone walking, sequential gating, the terminal reward
trait, catalog reachability, and the single-bar backward-compat path.
"""
from __future__ import annotations

import pytest

from aetherweave.agents.aspirations_agent import (
    AspirationsAgent,
    AspirationTemplate,
    MilestoneTemplate,
    load_aspirations_catalog,
)
from aetherweave.models import Aspiration, Character, Event, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _factory(ws):
    return lambda c: make_rng(ws.seed, ws.current_year, c)


def _world(seed=1, year=2020):
    prot = Character(id="p", name="P", birth_year=1990, is_protagonist=True)
    return WorldState(seed=seed, current_year=year, protagonist_id="p", characters={"p": prot})


def _emit(ws, tag, n=1):
    for _ in range(n):
        ws.event_log.append(Event(
            year=ws.current_year, category="social", title="x", description="x", tags=[tag],
        ))


# ---------------------------------------------------------------------- #
# Catalog reachability                                                    #
# ---------------------------------------------------------------------- #

# Tags real agents actually emit (verified against agent source). Every
# milestone target_tag in the catalog must be in this set so the ladder
# is reachable by construction.
_REACHABLE_TAGS = frozenset({
    "skill_milestone", "creative_success", "study_milestone",
    "athletic_milestone", "leadership", "cultural", "move",
    "new_tie", "marriage", "birth", "promo", "volunteer",
})


def test_every_milestone_tag_is_reachable() -> None:
    for tpl in load_aspirations_catalog():
        assert tpl.milestones, f"{tpl.id} has no milestone tree"
        for ms in tpl.milestones:
            assert ms.target_tag in _REACHABLE_TAGS, (
                f"{tpl.id} milestone {ms.id} uses unreachable tag "
                f"{ms.target_tag!r}"
            )


def test_milestones_have_ascending_or_distinct_thresholds() -> None:
    """Within a same-tag milestone run, required_counts must be strictly
    ascending so each milestone is a genuinely harder rung."""
    for tpl in load_aspirations_catalog():
        by_tag: dict[str, list[int]] = {}
        for ms in tpl.milestones or []:
            by_tag.setdefault(ms.target_tag, []).append(ms.required_count)
        for tag, counts in by_tag.items():
            assert counts == sorted(counts), (
                f"{tpl.id} same-tag '{tag}' milestones not ascending: {counts}"
            )


def test_every_aspiration_has_a_reward_trait() -> None:
    for tpl in load_aspirations_catalog():
        assert tpl.reward_trait, f"{tpl.id} has no reward_trait"


# ---------------------------------------------------------------------- #
# Milestone walk                                                          #
# ---------------------------------------------------------------------- #


def test_milestones_complete_in_order() -> None:
    ws = _world()
    prot = ws.protagonist()
    prot.aspirations.append(Aspiration(id="master_craft", title="Master a Craft"))
    agent = AspirationsAgent()
    asp = prot.aspirations[0]

    # 2 skill_milestones → only the first milestone (needs 2).
    _emit(ws, "skill_milestone", 2)
    agent.tick(ws, ws.current_year, _factory(ws))
    assert asp.milestones_completed == ["craft_breakthrough"]
    assert asp.progress == pytest.approx(0.25)
    assert not asp.achieved


def test_sequential_gating_blocks_later_milestones() -> None:
    """Even with enough events for milestone 3, milestone 2 must be reached
    first — the walk stops at the first unmet rung."""
    ws = _world()
    prot = ws.protagonist()
    prot.aspirations.append(Aspiration(id="social_butterfly", title="Social Butterfly"))
    agent = AspirationsAgent()
    asp = prot.aspirations[0]
    # 8 new_tie clears milestone 1 (3) and milestone 2 (8) but not 3 (15).
    _emit(ws, "new_tie", 8)
    agent.tick(ws, ws.current_year, _factory(ws))
    assert asp.milestones_completed == ["soc_first_circle", "soc_connected"]
    assert asp.progress == pytest.approx(2 / 3)


def test_full_completion_applies_reward_trait_and_achieves() -> None:
    ws = _world()
    prot = ws.protagonist()
    prot.traits.conscientiousness = 0.5
    prot.aspirations.append(Aspiration(id="master_craft", title="Master a Craft"))
    agent = AspirationsAgent()
    asp = prot.aspirations[0]
    before = prot.traits.conscientiousness
    # 14 skill_milestones clears all four rungs.
    _emit(ws, "skill_milestone", 14)
    events = agent.tick(ws, ws.current_year, _factory(ws))
    assert asp.achieved
    assert asp.progress == 1.0
    assert len(asp.milestones_completed) == 4
    # reward_trait conscientiousness +0.15 applied once.
    assert prot.traits.conscientiousness == pytest.approx(before + 0.15)
    assert any("achievement" in e.tags for e in events)
    assert sum(1 for e in events if "milestone" in e.tags) == 4


def test_reward_trait_clamped_to_band() -> None:
    ws = _world()
    prot = ws.protagonist()
    prot.traits.conscientiousness = 1.95  # near the +2 ceiling
    prot.aspirations.append(Aspiration(id="master_craft", title="Master a Craft"))
    agent = AspirationsAgent()
    _emit(ws, "skill_milestone", 14)
    agent.tick(ws, ws.current_year, _factory(ws))
    assert prot.traits.conscientiousness <= 2.0


def test_mixed_tag_milestones_gate_correctly() -> None:
    """family_legacy: marriage then birth. Birth events alone can't skip
    the marriage rung."""
    ws = _world()
    prot = ws.protagonist()
    prot.aspirations.append(Aspiration(id="family_legacy", title="Build a Family Legacy"))
    agent = AspirationsAgent()
    asp = prot.aspirations[0]
    # Only birth events — marriage milestone (first) is unmet → no progress.
    _emit(ws, "birth", 3)
    agent.tick(ws, ws.current_year, _factory(ws))
    assert asp.milestones_completed == []
    assert asp.progress == 0.0
    # Now a marriage lands → milestone 1, then the births count for 2 & 3.
    _emit(ws, "marriage", 1)
    agent.tick(ws, ws.current_year, _factory(ws))
    assert "fam_married" in asp.milestones_completed
    assert "fam_first_child" in asp.milestones_completed


def test_completed_aspiration_does_not_re_emit_or_re_reward() -> None:
    ws = _world()
    prot = ws.protagonist()
    prot.traits.conscientiousness = 0.5
    prot.aspirations.append(Aspiration(id="master_craft", title="Master a Craft"))
    agent = AspirationsAgent()
    _emit(ws, "skill_milestone", 14)
    agent.tick(ws, ws.current_year, _factory(ws))
    reward_after_first = prot.traits.conscientiousness
    # Tick again with more events — no second reward, no second celebration.
    ws.current_year += 1
    _emit(ws, "skill_milestone", 5)
    events = agent.tick(ws, ws.current_year, _factory(ws))
    assert prot.traits.conscientiousness == reward_after_first
    assert not any("achievement" in e.tags for e in events)


def test_milestone_walk_deterministic() -> None:
    def run():
        ws = _world(seed=7)
        prot = ws.protagonist()
        prot.aspirations.append(Aspiration(id="master_craft", title="Master a Craft"))
        agent = AspirationsAgent()
        out = []
        for yr in range(2020, 2040):
            ws.current_year = yr
            _emit(ws, "skill_milestone", 1)
            for e in agent.tick(ws, yr, _factory(ws)):
                if "milestone" in e.tags or "achievement" in e.tags:
                    out.append((yr, e.title))
        return out
    assert run() == run()


# ---------------------------------------------------------------------- #
# Backward-compat single-bar path                                         #
# ---------------------------------------------------------------------- #


def test_single_bar_path_still_works_for_milestone_free_template() -> None:
    """An aspiration template with no milestones uses the legacy
    single-progress-bar logic."""
    ws = _world()
    prot = ws.protagonist()
    prot.aspirations.append(Aspiration(id="legacy_goal", title="Legacy Goal"))
    agent = AspirationsAgent()
    # Inject a milestone-free template directly.
    agent._templates_by_id["legacy_goal"] = AspirationTemplate(
        id="legacy_goal", title="Legacy Goal", target_tag="promo",
        required_count=3, trait_match="ambition",
    )
    asp = prot.aspirations[0]
    _emit(ws, "promo", 2)
    agent.tick(ws, ws.current_year, _factory(ws))
    assert asp.progress == pytest.approx(2 / 3)
    assert not asp.achieved
    _emit(ws, "promo", 1)
    agent.tick(ws, ws.current_year, _factory(ws))
    assert asp.achieved
