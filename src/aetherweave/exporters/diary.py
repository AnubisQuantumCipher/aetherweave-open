"""JSON diary timeline exporter.

Renders a WorldState snapshot into a machine-readable JSON document that
captures the protagonist's biographical timeline as four parallel
streams: events, memories, aspirations, and earned ribbons. The output
is intended for downstream pipelines (data viz, third-party tooling,
ML corpora) that need a stable structured form of a life — the memoir
exporter covers the human-readable narrative version.

Pure on the world snapshot: nothing here needs the YearResult stream
that only the live engine maintains, so a saved life can be diary'd
from any context (CLI, TUI hook, tests). Idempotent: re-running against
the same world produces byte-identical output (sorted keys + sorted
events/memories/aspirations/ribbons).

Atomic on disk: writes to a sibling ``.tmp`` file then ``os.replace``s
into place, matching the persistence store pattern so an interrupted
write never leaves a half-written diary in the exports directory.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from aetherweave.agents.legacy import LegacyAgent, Ribbon
from aetherweave.models import WorldState


def export_diary(world: WorldState, out_path: Path) -> Path:
    """Render the diary JSON for ``world`` to ``out_path`` and return the path.

    Parent directory is created on demand. The write is atomic via
    tmp+rename so a crash mid-write leaves the previous artifact intact.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = _build_payload(world)
    # sort_keys keeps the output byte-stable across runs (dict iteration
    # order is insertion-ordered in CPython 3.7+, but explicit sorting
    # also pins ordering across pydantic field reordering).
    body = json.dumps(payload, indent=2, sort_keys=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    try:
        tmp.write_text(body)
        os.replace(tmp, out_path)
    except OSError:
        if tmp.exists():
            tmp.unlink()
        raise
    return out_path


# ---------------------------------------------------------------------------
# Payload construction
# ---------------------------------------------------------------------------


def _build_payload(world: WorldState) -> dict[str, Any]:
    prot = world.protagonist()
    ocean = prot.traits.to_ocean_unit()
    # Peak vitality proxy mirrors the memoir exporter — current vitality
    # is the cheapest defensible peak when we don't have the YearResult
    # stream; LegacyAgent gates a couple of ribbons on it.
    peak_vitality = float(prot.health.vitality)

    events = sorted(
        ({
            "year": ev.year,
            "category": ev.category,
            "title": ev.title,
            "description": ev.description,
            "valence": _event_valence(ev.impacts),
            "tags": list(ev.tags),
        } for ev in world.event_log),
        key=lambda e: (e["year"], e["title"]),
    )

    memories = sorted(
        ({
            "year": mem.year,
            "text": mem.text,
            "valence": mem.valence,
            "tags": list(mem.tags),
            "salience": mem.salience,
        } for mem in prot.memories),
        key=lambda m: (m["year"], m["text"]),
    )

    aspirations = sorted(
        ({
            "id": asp.id,
            "title": asp.title,
            "target_year": asp.target_year,
            "progress": asp.progress,
            "achieved": asp.achieved,
        } for asp in prot.aspirations),
        key=lambda a: (a["target_year"], a["id"]),
    )

    ribbons = sorted(
        ({
            "id": rib.id,
            "title": rib.title,
            "description": rib.description,
        } for rib in _evaluate_ribbons(world, peak_vitality)),
        key=lambda r: r["id"],
    )

    return {
        "protagonist": {
            "name": prot.name,
            "birth_year": prot.birth_year,
            "current_year": world.current_year,
            "ocean_unit": list(ocean),
        },
        "events": events,
        "memories": memories,
        "aspirations": aspirations,
        "ribbons_earned": ribbons,
    }


def _event_valence(impacts: dict[str, float]) -> float:
    """Project an event's impact dict to a single signed valence float.

    Mirrors the convention the memory/narrative subsystem uses: positive
    impacts on vitality/mental_stability/performance_score are good
    valence; positive impacts on stress_load are bad valence. Sum across
    all signed contributions and pass through tanh to keep the result
    in (-1, 1) — the same range Memory.valence uses, so the diary's
    event valence stays comparable to memory valence.
    """
    if not impacts:
        return 0.0
    # Stress is the only common signal where "more" is negative valence;
    # everything else (vitality, performance, fame, etc.) is positive
    # when up. Kept narrow rather than parsing every model field.
    NEGATIVE_AXES = {"stress_load"}
    score = 0.0
    for key, val in impacts.items():
        signed = -float(val) if key in NEGATIVE_AXES else float(val)
        score += signed
    # tanh squash so a runaway impact value doesn't dominate. Avoids
    # importing numpy for a one-liner.
    import math
    return math.tanh(score / 20.0)


def _evaluate_ribbons(world: WorldState, peak_vitality: float) -> list[Ribbon]:
    """Best-effort ribbon evaluation — empty list on any catalog failure.

    Same fail-soft contract as the memoir exporter: a missing or
    malformed catalog must not crash a diary export.
    """
    try:
        return LegacyAgent().evaluate(world, peak_vitality=peak_vitality)
    except (FileNotFoundError, ValueError):
        return []


__all__ = ["export_diary"]
