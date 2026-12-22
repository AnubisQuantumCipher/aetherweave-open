"""Tests for the ContextTabs right-rail pure renderers."""
from __future__ import annotations

from aetherweave.models.aspirations import Aspiration
from aetherweave.models.skill_progress import SkillProgress
from aetherweave.ui.widgets.context_tabs import (
    ContextTabs,
    render_aspirations,
    render_ribbons_progress,
    render_skills,
)


def test_render_aspirations_lists_three_titles():
    aspirations = [
        Aspiration(id="a1", title="Become a poet", progress=0.25),
        Aspiration(id="a2", title="Run a marathon", progress=0.6),
        Aspiration(id="a3", title="Visit Kyoto", progress=1.0, achieved=True),
    ]
    out = render_aspirations(aspirations)
    assert "Become a poet" in out
    assert "Run a marathon" in out
    assert "Visit Kyoto" in out
    # One line per aspiration -> two newlines for three entries.
    assert out.count("\n") == 2


def test_render_aspirations_empty_collapses_to_placeholder():
    out = render_aspirations([])
    assert out
    assert "no aspirations" in out


def test_render_aspirations_accepts_plain_dicts():
    # The dashboard sometimes hands raw dicts (legacy surface). Renderer
    # is duck-typed on purpose — title is mandatory, progress/achieved
    # default to neutral.
    aspirations = [
        {"title": "Save the bees", "progress": 0.4, "achieved": False},
        {"title": "Write a novel"},
    ]
    out = render_aspirations(aspirations)
    assert "Save the bees" in out
    assert "Write a novel" in out


def test_render_skills_sorts_descending():
    skills = {
        "guitar": 2.0,
        "writing": 8.5,
        "cooking": 5.25,
    }
    out = render_skills(skills)
    lines = out.splitlines()
    # Highest level first, ties broken by name ascending.
    assert lines[0].startswith("writing")
    assert lines[1].startswith("cooking")
    assert lines[2].startswith("guitar")
    # Each row carries the formatted level.
    assert "8.50" in lines[0]
    assert "5.25" in lines[1]
    assert "2.00" in lines[2]


def test_render_skills_accepts_skill_progress_objects():
    skills = {
        "rust": SkillProgress(skill="rust", level=4.0),
        "piano": SkillProgress(skill="piano", level=7.5),
    }
    out = render_skills(skills)
    lines = out.splitlines()
    assert lines[0].startswith("piano")
    assert lines[1].startswith("rust")


def test_render_skills_empty_collapses_to_placeholder():
    assert "no skills" in render_skills({})


def test_render_ribbons_progress_shows_n_of_m():
    out = render_ribbons_progress(3, 12)
    assert "3 / 12" in out


def test_render_ribbons_progress_zero_total_does_not_divide():
    out = render_ribbons_progress(0, 0)
    assert "0 / 0" in out


def test_render_ribbons_progress_clamps_earned_over_total():
    # Defensive: a stale earned count should never overflow the bar.
    out = render_ribbons_progress(99, 5)
    assert "5 / 5" in out


def test_context_tabs_widget_constructs():
    # Constructor wiring guard — full mount needs an App context, which the
    # screens tests cover. We just verify the reactive defaults so the
    # right-rail composition is stable.
    widget = ContextTabs()
    assert widget.aspirations == []
    assert widget.skills == {}
    assert widget.ribbons_earned == 0
    assert widget.ribbons_total == 0
