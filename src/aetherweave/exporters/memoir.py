"""Markdown memoir exporter.

Renders a WorldState into a single Markdown document with:

  * Title + lifespan stat block.
  * Table of contents (anchor links to the six headed sections below).
  * Five chapter narratives synthesised via NarrativeWeaver.chapter_summary
    (childhood / youth / midlife / late / twilight) — the same era
    bounds the postmortem screen uses, so on-disk memoir text reads as
    a superset of the in-app modal.
  * Key events list, capped + sorted by year so a long life doesn't
    blow the file with hundreds of lines.
  * Relationships table sorted by salience desc — mirrors the
    postmortem's "closest ties" section.
  * Earned ribbons (LegacyAgent) — best-effort, empty on catalog miss.
  * Two-sentence final reflection (NarrativeWeaver.final_reflection).

Pure on the world snapshot: deriving peak vitality from the
protagonist's current health.vitality keeps the function callable from
any saved-life context (CLI, TUI hook) without needing the YearResult
stream that only the live engine maintains.

Idempotent: writes whole-file via ``Path.write_text``; re-running
against the same world overwrites the previous artifact unchanged.
"""
from __future__ import annotations

from pathlib import Path

from aetherweave.agents.legacy import LegacyAgent, Ribbon
from aetherweave.agents.narrative_weaver import (
    ERA_BOUNDS,
    ERA_LABELS,
    NarrativeWeaver,
    era_year_range,
)
from aetherweave.models import Event, WorldState

# Cap on the number of events rendered in the "Key events" section so a
# noisy life (chaos-heavy, multi-decade) doesn't produce a memoir that
# scrolls forever. Events are ranked by absolute impact magnitude so the
# top entries are the ones that actually moved the needle.
_MAX_KEY_EVENTS: int = 25

# Cap on rendered relationships — matches the postmortem screen so the
# memoir reads as a print-friendly version of the on-screen review.
_MAX_RELATIONSHIPS: int = 8

# Qualitative bands for the Affection column. Without these the column
# rendered a single integer (often "+0" for the many salient-but-cool
# ties created by passive co-existence) which read like a placeholder.
# Bands let the reader see consequence at a glance — "warm" vs "cold"
# is the actual relational fact the memoir is supposed to convey.
# Bounds are inclusive on the lower edge and use ``Relationship``'s
# native [-100, 100] scale.
_AFFECTION_BANDS: tuple[tuple[float, str], ...] = (
    (60.0, "devoted"),
    (30.0, "warm"),
    (10.0, "fond"),
    (-10.0, "neutral"),
    (-30.0, "cool"),
    (-60.0, "strained"),
    (-100.0, "hostile"),
)


def _affection_label(value: float) -> str:
    """Return the qualitative band for an affection value.

    Walks the bands top-down and picks the first whose lower bound the
    value clears. The final band's lower bound is -100, so any in-range
    value resolves to a label; values outside the documented range are
    pinned by ``Relationship``'s validator before they ever reach here.
    """
    for lower, label in _AFFECTION_BANDS:
        if value >= lower:
            return label
    # Defensive: only reachable if a future change relaxes the scale.
    return "unknown"

# Anchor slugs for the table of contents. Kept aligned with the headings
# emitted below so a reader clicking a TOC entry actually lands on the
# right section.
_TOC_ENTRIES: tuple[tuple[str, str], ...] = (
    ("Chapters", "chapters"),
    ("Key events", "key-events"),
    ("Relationships", "relationships"),
    ("Ribbons", "ribbons"),
    ("Reflection", "reflection"),
)


def export_memoir(world: WorldState, out_path: Path) -> Path:
    """Render the memoir for ``world`` to ``out_path`` and return the path.

    The parent directory is created on demand. The write is whole-file,
    so the function is idempotent on the same world snapshot.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(_render_memoir(world))
    return out_path


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _render_memoir(world: WorldState) -> str:
    prot = world.protagonist()
    end_year = prot.death_year if prot.death_year is not None else world.current_year
    years_lived = max(0, end_year - prot.birth_year)
    # Current vitality is the cheapest defensible proxy for peak when we
    # don't have the YearResult stream. LegacyAgent gates a couple of
    # ribbons on peak; using the current value means a memoir exported
    # mid-life still mirrors the in-app evaluation.
    peak_vitality = float(prot.health.vitality)
    weaver = NarrativeWeaver()

    lines: list[str] = []

    # --- Title block ---
    lines.append(f"# In memory of {prot.name}")
    lines.append("")
    lines.append(f"- **Lifespan:** {prot.birth_year}–{end_year} ({years_lived} years)")
    lines.append(f"- **Seed:** {world.seed}")
    lines.append(f"- **World year at export:** {world.current_year}")
    if prot.death_year is None:
        lines.append("- **Status:** still living")
    else:
        lines.append(f"- **Status:** deceased ({prot.death_year})")
    lines.append("")

    # --- Table of contents ---
    lines.append("## Table of contents")
    lines.append("")
    for label, slug in _TOC_ENTRIES:
        lines.append(f"- [{label}](#{slug})")
    lines.append("")

    # --- Chapters (5 eras) ---
    lines.append("## Chapters")
    lines.append("")
    for era_key, _lo, _hi in ERA_BOUNDS:
        start, end = era_year_range(prot.birth_year, end_year, era_key)
        label = ERA_LABELS[era_key]
        lines.append(f"### {label}")
        lines.append("")
        if start == end:
            lines.append("_Did not live to see it._")
        else:
            lines.append(weaver.chapter_summary(world, (era_key, start, end)))
        lines.append("")

    # --- Key events ---
    lines.append("## Key events")
    lines.append("")
    key_events = _select_key_events(world.event_log)
    if not key_events:
        lines.append("_No recorded events._")
    else:
        for ev in key_events:
            description = " ".join(ev.description.splitlines())
            if ev.title == "Wedding day" and description == "The ceremony itself.":
                description = "A ceremony was recorded; participants were not recorded in this save."
            lines.append(f"- **Year {ev.year} — {ev.title}** _({ev.category})_: {description}")
    lines.append("")

    # --- Relationships ---
    lines.append("## Relationships")
    lines.append("")
    rels = _top_relationships_by_salience(world, limit=_MAX_RELATIONSHIPS)
    if not rels:
        lines.append("_No persistent ties recorded._")
    else:
        lines.append("| Name | Salience | Affection | Trust |")
        lines.append("| --- | ---: | ---: | ---: |")
        for name, aff, trust, sal in rels:
            # Pair the signed numeric value with a qualitative band so
            # the column carries actual meaning even when the engine
            # left affection near zero. One decimal of precision keeps
            # small movements ("+2.5") visible — the prior ":+.0f"
            # collapsed them to "+0" and read like a placeholder.
            band = _affection_label(aff)
            lines.append(
                f"| {name} | {sal:.1f} | {aff:+.1f} ({band}) | {trust:.0f} |"
            )
    lines.append("")

    # --- Ribbons ---
    lines.append("## Ribbons")
    lines.append("")
    ribbons = _evaluate_ribbons(world, peak_vitality)
    if not ribbons:
        lines.append("_No ribbons earned._")
    else:
        for rib in ribbons:
            lines.append(f"- **{rib.title}** — {rib.description}")
    lines.append("")

    # --- Reflection ---
    lines.append("## Reflection")
    lines.append("")
    lines.append(weaver.final_reflection(world))
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _select_key_events(events: list[Event]) -> list[Event]:
    """Pick at most ``_MAX_KEY_EVENTS`` events ranked by impact magnitude.

    We use the sum of absolute impact values as a cheap proxy for "how
    much did this matter" — an event that moved vitality by 20 and
    stress by 10 ranks above a pure-flavor entry with zero impacts.
    Ties resolve by chronological year so the slice still reads in
    narrative order. Final output is re-sorted by year for chronological
    presentation in the memoir.
    """
    if not events:
        return []

    def score(ev: Event) -> float:
        return sum(abs(float(v)) for v in ev.impacts.values())

    # Primary: impact magnitude desc; secondary: year asc for tie stability.
    ranked = sorted(events, key=lambda e: (-score(e), e.year))
    keep = ranked[:_MAX_KEY_EVENTS]
    keep.sort(key=lambda e: (e.year, e.title))
    return keep


def _top_relationships_by_salience(
    world: WorldState,
    limit: int,
) -> list[tuple[str, float, float, float]]:
    """Mirror of postmortem.top_relationships_by_salience.

    Duplicated structurally (not re-imported) because the postmortem
    helper is private to the UI screen module and depends on textual
    being importable. The memoir exporter must work in headless
    contexts (CLI subcommand, test harness) where pulling in textual
    is wasteful and sometimes broken on CI display-less runners.
    """
    pid = world.protagonist_id
    by_target: dict[str, tuple[float, float, float]] = {}
    for (a, b), rel in world.graph.edges.items():
        if a != pid:
            continue
        by_target[b] = (rel.affection, rel.trust, rel.salience)
    for (a, b), rel in world.graph.edges.items():
        if b != pid or a in by_target:
            continue
        by_target[a] = (rel.affection, rel.trust, rel.salience)
    rows: list[tuple[str, float, float, float]] = []
    for other_id, (aff, trust, sal) in by_target.items():
        other = world.characters.get(other_id)
        if other is None:
            continue
        rows.append((other.name, aff, trust, sal))
    rows.sort(key=lambda r: (r[3], r[1]), reverse=True)
    return rows[:limit]


def _evaluate_ribbons(world: WorldState, peak_vitality: float) -> list[Ribbon]:
    """Best-effort ribbon evaluation — empty list on any catalog failure.

    LegacyAgent loads its YAML catalog lazily, so a missing or malformed
    file shouldn't crash a memoir export. Tests run against the bundled
    catalog; production runs against the same.
    """
    try:
        return LegacyAgent().evaluate(world, peak_vitality=peak_vitality)
    except (FileNotFoundError, ValueError):
        return []


__all__ = ["export_memoir"]
