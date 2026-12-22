"""JSON diary timeline exporter — unit tests.

Hand-builds a small WorldState rather than depending on a full sim run,
so the assertions exercise the exporter's payload shape, ordering, and
idempotence directly without coupling to engine balance changes.
"""
from __future__ import annotations

import json
from pathlib import Path

from aetherweave.exporters import export_diary
from aetherweave.exporters.diary import _build_payload
from aetherweave.models import (
    Aspiration,
    Character,
    Event,
    Memory,
    TraitVector,
    WorldState,
)


def _build_world() -> WorldState:
    """Compact protagonist-only world with one of each timeline element."""
    prot_id = "prot_diary"
    prot = Character(
        id=prot_id,
        name="Diary Subject",
        birth_year=1970,
        death_year=None,
        is_protagonist=True,
        traits=TraitVector(openness=0.5, conscientiousness=0.2),
        memories=[
            Memory(
                year=1988,
                text="First day of college.",
                valence=0.6,
                tags=["education", "joy"],
                salience=0.9,
            ),
            Memory(
                year=1975,
                text="Earliest summer memory.",
                valence=0.4,
                tags=["family"],
                salience=0.5,
            ),
        ],
        aspirations=[
            Aspiration(id="finish_book", title="Finish the book", target_year=2010, progress=0.4),
            Aspiration(id="run_marathon", title="Run a marathon", target_year=2005, progress=1.0, achieved=True),
        ],
    )
    world = WorldState(
        seed=99,
        current_year=2000,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )
    # Two events, intentionally out of insertion order so the test
    # exercises the chronological sort.
    world.event_log.append(
        Event(
            year=1995,
            category="career",
            title="Hired",
            description="Joined first firm.",
            impacts={"performance_score": 0.1, "stress_load": 0.05},
            tags=["career"],
        )
    )
    world.event_log.append(
        Event(
            year=1988,
            category="social",
            title="Met best friend",
            description="A formative friendship begins.",
            impacts={"mental_stability": 4.0},
            tags=["social", "joy"],
        )
    )
    return world


def test_export_diary_writes_expected_shape(tmp_path: Path) -> None:
    world = _build_world()
    out = tmp_path / "diary.json"
    returned = export_diary(world, out)

    assert returned == out
    assert out.exists()
    payload = json.loads(out.read_text())

    # Protagonist block matches the spec.
    prot_block = payload["protagonist"]
    assert prot_block["name"] == "Diary Subject"
    assert prot_block["birth_year"] == 1970
    assert prot_block["current_year"] == 2000
    ocean = prot_block["ocean_unit"]
    assert isinstance(ocean, list) and len(ocean) == 5
    assert all(0.0 <= v <= 1.0 for v in ocean)

    # Events: sorted by year and carry the contracted fields.
    events = payload["events"]
    assert len(events) == 2
    assert [e["year"] for e in events] == [1988, 1995]
    first = events[0]
    assert set(first.keys()) == {"year", "category", "title", "description", "valence", "tags"}
    assert first["title"] == "Met best friend"
    assert first["category"] == "social"
    assert first["tags"] == ["social", "joy"]
    assert isinstance(first["valence"], float)

    # Memories: sorted by year, full field set.
    memories = payload["memories"]
    assert [m["year"] for m in memories] == [1975, 1988]
    assert memories[1]["text"] == "First day of college."
    assert memories[1]["salience"] == 0.9
    assert memories[1]["tags"] == ["education", "joy"]

    # Aspirations: sorted by target_year, full field set.
    aspirations = payload["aspirations"]
    assert [a["id"] for a in aspirations] == ["run_marathon", "finish_book"]
    assert aspirations[0]["achieved"] is True
    assert aspirations[1]["progress"] == 0.4

    # Ribbons: present (list, possibly empty for a hand-built minimal
    # world — assert structure, not contents).
    ribbons = payload["ribbons_earned"]
    assert isinstance(ribbons, list)
    for rib in ribbons:
        assert set(rib.keys()) == {"id", "title", "description"}


def test_export_diary_is_idempotent(tmp_path: Path) -> None:
    """Re-running against the same world produces byte-identical output."""
    world = _build_world()
    out = tmp_path / "diary.json"
    export_diary(world, out)
    first = out.read_text()
    export_diary(world, out)
    second = out.read_text()
    assert first == second


def test_export_diary_creates_parent_directory(tmp_path: Path) -> None:
    """The exporter creates missing parent dirs (matches memoir contract)."""
    world = _build_world()
    nested = tmp_path / "exports" / "subdir" / "diary.json"
    written = export_diary(world, nested)
    assert written.exists()
    assert nested.parent.is_dir()


def test_export_diary_atomic_no_tmp_left(tmp_path: Path) -> None:
    """After a successful write the sibling .tmp file is gone."""
    world = _build_world()
    out = tmp_path / "diary.json"
    export_diary(world, out)
    assert out.exists()
    # tmp path uses suffix ".json.tmp" — must not linger.
    assert not (tmp_path / "diary.json.tmp").exists()


def test_event_valence_is_signed_and_bounded() -> None:
    """The event valence projection lives in (-1, 1) and signs stress correctly."""
    from aetherweave.exporters.diary import _event_valence

    # Positive valence — vitality up.
    assert _event_valence({"vitality": 10.0}) > 0
    # Stress load up should be negative valence.
    assert _event_valence({"stress_load": 0.5}) < 0
    # Empty impact dict -> exactly zero.
    assert _event_valence({}) == 0.0
    # Bound check: a huge impact still stays in [-1, 1] (tanh saturates
    # to 1.0 at float precision for sufficiently large arguments).
    huge = _event_valence({"vitality": 10_000.0})
    assert -1.0 <= huge <= 1.0


def test_build_payload_top_level_keys() -> None:
    """Defensive: the contracted top-level keys are exactly these five."""
    world = _build_world()
    payload = _build_payload(world)
    assert set(payload.keys()) == {
        "protagonist",
        "events",
        "memories",
        "aspirations",
        "ribbons_earned",
    }
