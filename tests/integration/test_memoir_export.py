"""Memoir markdown exporter — end-to-end against a 30-year sim."""
from __future__ import annotations

from pathlib import Path

import pytest

from aetherweave.exporters import export_memoir
from aetherweave.simulation import create_initial_world, default_director


@pytest.mark.integration
def test_export_memoir_writes_markdown_with_chapter_heading(tmp_path: Path) -> None:
    # 30-year run: long enough that at least the childhood + youth eras
    # have lived years (so chapter rendering exercises the populated
    # path, not just the "did not live to see it" fallback).
    world = create_initial_world(seed=1729)
    director = default_director(world)
    for _ in range(30):
        res = director.run_year()
        if res.death_occurred:
            break

    out = tmp_path / "memoir.md"
    returned = export_memoir(world, out)

    assert returned == out
    assert out.exists()
    body = out.read_text()
    assert body.strip(), "memoir file should be non-empty"

    # Title + protagonist appears.
    prot_name = world.protagonist().name
    assert f"# In memory of {prot_name}" in body

    # Table of contents present.
    assert "## Table of contents" in body

    # At least one chapter heading rendered. ERA_LABELS contains the
    # five canonical era names; any of them showing up satisfies the
    # "contains at least one chapter heading" contract from the spec.
    from aetherweave.agents.narrative_weaver import ERA_LABELS

    assert any(f"### {label}" in body for label in ERA_LABELS.values()), (
        "expected at least one era chapter heading in memoir markdown"
    )

    # Sections promised by the spec all render.
    for section in ("## Chapters", "## Key events", "## Relationships", "## Ribbons", "## Reflection"):
        assert section in body, f"missing section: {section}"


@pytest.mark.integration
def test_export_memoir_is_idempotent(tmp_path: Path) -> None:
    """Re-running against the same world produces the same bytes."""
    world = create_initial_world(seed=4242)
    director = default_director(world)
    for _ in range(15):
        res = director.run_year()
        if res.death_occurred:
            break

    out = tmp_path / "memoir.md"
    export_memoir(world, out)
    first = out.read_text()
    export_memoir(world, out)
    second = out.read_text()
    assert first == second
