"""Rich postmortem screen — body-text rendering contract.

Pins the multi-section layout (header, vital arc, chapters,
relationships, ribbons, reflection, footer) without booting a Textual
App. Each section is exercised via the pure ``render_postmortem_text``
entrypoint plus the two new NarrativeWeaver methods.
"""
from __future__ import annotations

from aetherweave.agents.narrative_weaver import (
    ERA_BOUNDS,
    NarrativeWeaver,
    era_year_range,
)
from aetherweave.models import YearResult
from aetherweave.simulation import Director, create_initial_world
from aetherweave.ui.screens import (
    render_postmortem_text,
    top_relationships_by_salience,
    vital_sparkline,
)


def _run_until_death(seed: int = 1729, max_years: int = 120) -> tuple[object, list[YearResult], float]:
    """Drive a world to natural death (or max_years) so the postmortem
    has a finished life to summarise. Returns (world, results, peak).
    """
    world = create_initial_world(seed=seed)
    director = Director(world)
    results: list[YearResult] = []
    peak = world.protagonist().health.vitality
    for _ in range(max_years):
        res = director.run_year()
        results.append(res)
        v = world.protagonist().health.vitality
        if v > peak:
            peak = v
        if res.death_occurred:
            break
    return world, results, peak


def test_render_postmortem_text_non_empty_with_all_sections():
    world, results, peak = _run_until_death()
    body = render_postmortem_text(world, results, peak)

    # Non-empty + multi-section: assert the section headers we ship.
    assert body
    assert "In memory of" in body
    assert "Lifespan:" in body
    assert "Cause:" in body
    assert "Vital arc" in body
    assert "Chapters:" in body
    assert "Closest ties" in body
    assert "Earned ribbons:" in body
    assert "Final reflection:" in body


def test_vital_sparkline_uses_quantised_charset():
    world, results, peak = _run_until_death()
    spark = vital_sparkline(results)
    assert spark
    # Every character must come from the documented 9-step ramp (incl. space).
    allowed = set(" ▁▂▃▄▅▆▇█")
    assert set(spark) <= allowed
    # One char per YearResult that carried a vitality delta — and the
    # engine writes one each tick — so length must match results count.
    assert len(spark) == len(results)


def test_vital_sparkline_empty_when_no_results():
    assert vital_sparkline([]) == ""


def test_chapter_summary_renders_per_era():
    world, _results, _peak = _run_until_death()
    prot = world.protagonist()
    end_year = prot.death_year if prot.death_year is not None else world.current_year
    weaver = NarrativeWeaver()

    seen_eras: set[str] = set()
    for era_key, _lo, _hi in ERA_BOUNDS:
        start, end = era_year_range(prot.birth_year, end_year, era_key)
        if start == end:
            continue  # era falls beyond lifespan; skip
        summary = weaver.chapter_summary(world, (era_key, start, end))
        # At minimum a lead sentence; usually 2-3.
        assert summary
        assert summary.rstrip()[-1] in ".!?"
        seen_eras.add(era_key)
    # A normal-length life should reach at least three eras.
    assert len(seen_eras) >= 3


def test_final_reflection_is_two_sentences():
    world, _results, _peak = _run_until_death()
    weaver = NarrativeWeaver()
    text = weaver.final_reflection(world)
    assert text
    # Two sentences = at least one terminal period followed by a space.
    # Be permissive: ! and ? also count as terminals.
    terminals = sum(text.count(c) for c in (".", "!", "?"))
    assert terminals >= 2


def test_top_relationships_by_salience_sorted_and_unique():
    world, _results, _peak = _run_until_death()
    rows = top_relationships_by_salience(world, limit=5)
    # At least one tie exists in a fully-run life (parents seeded at birth).
    assert rows
    salience_vals = [sal for _, _, _, sal in rows]
    assert salience_vals == sorted(salience_vals, reverse=True)
    names = [n for n, *_ in rows]
    assert len(names) == len(set(names))


def test_render_postmortem_text_handles_short_run():
    """Render must not crash on a life that ends before twilight.

    Synthetic: a world with only a year of results — sparkline still
    renders, eras past death are reported as 'did not live to see it',
    and the body is still non-empty.
    """
    world = create_initial_world(seed=42)
    director = Director(world)
    res = director.run_year()
    # Force death so eras after the first one register as un-lived.
    world.protagonist().death_year = world.current_year
    body = render_postmortem_text(world, [res], peak_vitality=80.0)
    assert "did not live to see it." in body
    assert "Final reflection:" in body
