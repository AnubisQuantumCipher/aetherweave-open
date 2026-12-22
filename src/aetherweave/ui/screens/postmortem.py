"""
Postmortem screen — rich multi-section life review.

Shown after the protagonist dies. Renders six sections plus a footer:

  1. Header        — name, lifespan span, cause, era summary.
  2. Vital arc     — ASCII sparkline of per-year vitality.
  3. Chapters      — 5 era summaries (childhood/youth/midlife/late/twilight)
                     synthesised via NarrativeWeaver.chapter_summary.
  4. Relationships — top 5 peers by salience, one summary line each.
  5. Earned ribbons— list of any LegacyAgent ribbons that passed.
  6. Final         — 2-sentence weaver synthesis (final_reflection).
  Footer           — [C]ontinue as child / [E]xport memoir / [Q]uit.

The screen returns a child id (str) when the operator picks
"Continue as <child>" or hits 'C' with eligible children; otherwise
``None`` (quit / export / close), matching the contract `aetherweave.ui.app`
already relies on. Export does not change the protagonist, so it returns
``None`` after writing a memoir file under ``reports/``.

All formatting helpers are pure so tests can render the body text
without booting a Textual App. ``render_postmortem_text(world, results,
peak_vitality)`` is the public test entrypoint.
"""
from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static

from aetherweave.agents.legacy import LegacyAgent, Ribbon
from aetherweave.agents.narrative_weaver import (
    ERA_BOUNDS,
    ERA_LABELS,
    NarrativeWeaver,
    era_year_range,
)
from aetherweave.models import WorldState, YearResult
from aetherweave.simulation import living_children_of_protagonist

# ASCII characters used for the vitality sparkline. Eight steps gives a
# clean linear quantisation across the 0-100 vitality scale. Kept
# module-level so tests can assert the character set is the intended one.
_SPARKLINE_CHARS: tuple[str, ...] = (
    " ", "▁", "▂", "▃", "▄", "▅", "▆", "▇", "█",
)


def _years_lived(world: WorldState) -> int:
    """Age at death (or current age if still alive). Never negative."""
    prot = world.protagonist()
    end_year = prot.death_year if prot.death_year is not None else world.current_year
    return max(0, end_year - prot.birth_year)


def _cause_of_death(results: list[YearResult]) -> str | None:
    """Pull cause from the most recent YearResult that recorded a death."""
    for res in reversed(results):
        if not res.death_occurred:
            continue
        # Engine stores cause both in deltas and as the last event title.
        cause = res.deltas.get("cause_of_death") if isinstance(res.deltas, dict) else None
        if isinstance(cause, str) and cause:
            return cause
        for ev in reversed(res.events):
            if ev.category == "health" and ev.title.lower().startswith("death by "):
                return ev.title[len("Death by "):].strip().rstrip(".")
        return None
    return None


def top_relationships(world: WorldState, limit: int = 3) -> list[tuple[str, float]]:
    """Return [(name_of_other, affection), ...] sorted by affection desc.

    Uses directed edges *from* the protagonist (those reflect how the
    protagonist felt about each peer). Falls back to the other direction
    only if the outgoing edge is missing — keeps the list one row per
    peer even though the graph is directed.

    Retained from the prior simple postmortem; section 4 uses the new
    salience-sorted variant below for richer summaries.
    """
    pid = world.protagonist_id
    by_target: dict[str, float] = {}
    for (a, b), rel in world.graph.edges.items():
        if a == pid:
            by_target[b] = max(by_target.get(b, float("-inf")), rel.affection)
    # Fill any peer that only has an incoming edge so they aren't invisible.
    for (a, b), rel in world.graph.edges.items():
        if b == pid and a not in by_target:
            by_target[a] = rel.affection
    rows: list[tuple[str, float]] = []
    for other_id, aff in by_target.items():
        other = world.characters.get(other_id)
        if other is None:
            continue
        rows.append((other.name, aff))
    rows.sort(key=lambda r: r[1], reverse=True)
    return rows[:limit]


def top_relationships_by_salience(
    world: WorldState,
    limit: int = 5,
) -> list[tuple[str, float, float, float]]:
    """Return (name, affection, trust, salience) sorted by salience desc.

    Section 4 of the rich postmortem prefers salience over raw affection
    because a forgotten high-affection edge (decayed over decades) reads
    as less central to the protagonist's life than a recent edge with
    moderate warmth. Salience is exactly the "how alive is this tie"
    signal — see RelationshipGraph.tick.

    Aggregation rule mirrors :func:`top_relationships`: one row per
    peer, preferring outgoing edges (how the protagonist felt) and
    falling back to incoming where outgoing is missing.
    """
    pid = world.protagonist_id
    by_target: dict[str, tuple[float, float, float]] = {}
    # First pass: outgoing edges.
    for (a, b), rel in world.graph.edges.items():
        if a != pid:
            continue
        by_target[b] = (rel.affection, rel.trust, rel.salience)
    # Second pass: incoming edges only for peers we haven't seen yet,
    # so directed-graph quirks don't drop a peer entirely.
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
    # Sort by salience desc, then affection desc as deterministic tiebreaker.
    rows.sort(key=lambda r: (r[3], r[1]), reverse=True)
    return rows[:limit]


def vital_sparkline(results: list[YearResult]) -> str:
    """Build an inline ASCII sparkline of per-year vitality.

    Reads ``deltas['vitality']`` from each YearResult (the engine writes
    a float each tick — see engine.run_year). Returns an empty string
    when there's nothing to plot so the section can be cleanly omitted.

    The mapping is linear across [0, 100] onto the nine-step character
    ramp in :data:`_SPARKLINE_CHARS`. We deliberately use a fixed 0-100
    scale (not min-max normalised) so the visual height encodes absolute
    vitality, not relative drift — a flat sparkline at the top reads as
    "healthy throughout" rather than "no change."
    """
    samples: list[float] = []
    for res in results:
        v = res.deltas.get("vitality") if isinstance(res.deltas, dict) else None
        if isinstance(v, (int, float)):
            samples.append(float(v))
    if not samples:
        return ""
    n_chars = len(_SPARKLINE_CHARS) - 1  # last index
    out: list[str] = []
    for v in samples:
        # Clamp into [0, 100] before quantising; downstream agents are
        # supposed to keep vitality in range but defending here means a
        # rogue impact value can never break the sparkline.
        clamped = max(0.0, min(100.0, v))
        idx = int(round(clamped / 100.0 * n_chars))
        out.append(_SPARKLINE_CHARS[idx])
    return "".join(out)


def derive_accolades(
    world: WorldState,
    results: list[YearResult],
    peak_vitality: float,
) -> list[str]:
    """Return 2-4 short, plain-English accolades describing the run.

    Retained from the prior screen so callers that imported it (and the
    existing test suite) keep working. The rich postmortem now leans on
    ribbons + chapter summaries for the narrative weight, but accolades
    are still a useful header companion.
    """
    accolades: list[str] = []
    prot = world.protagonist()
    years = _years_lived(world)

    if years >= 90:
        accolades.append(f"Lived a long life — {years} years")
    elif years >= 70:
        accolades.append(f"Reached {years} years")
    elif years <= 30 and prot.death_year is not None:
        accolades.append(f"Cut short at {years}")

    if peak_vitality >= 90:
        accolades.append(f"Peak vitality {peak_vitality:.0f} — vigorous prime")
    elif peak_vitality >= 75:
        accolades.append(f"Peak vitality {peak_vitality:.0f}")

    career_changes = len(prot.career.history)
    if career_changes >= 5:
        accolades.append(f"{career_changes} career milestones")
    elif career_changes >= 1:
        accolades.append(f"Worked through {career_changes} career chapter(s)")

    edges = len(world.graph.edges)
    if edges >= 8:
        accolades.append(f"Wove {edges} relationships into the social graph")

    if not accolades:
        accolades.append(f"Lived {years} year(s) under seed {world.seed}")
    if len(accolades) < 2:
        accolades.append("A quiet, unremarkable life")

    return accolades[:4]


def _evaluate_ribbons(world: WorldState, peak_vitality: float) -> list[Ribbon]:
    """Best-effort ribbon evaluation — empty list on any catalog failure."""
    try:
        return LegacyAgent().evaluate(world, peak_vitality=peak_vitality)
    except (FileNotFoundError, ValueError):
        return []


def render_postmortem_text(
    world: WorldState,
    results: list[YearResult],
    peak_vitality: float,
) -> str:
    """Render the full body text of the postmortem.

    Pure function — no Textual deps, no I/O. The Screen consumes this
    when it composes Static widgets, and tests can call it directly to
    assert non-empty output without booting an App.
    """
    prot = world.protagonist()
    years = _years_lived(world)
    cause = _cause_of_death(results) or "—"
    end_year = (
        prot.death_year if prot.death_year is not None else world.current_year
    )
    span = f"{prot.birth_year}–{end_year}"

    weaver = NarrativeWeaver()  # memory-less is fine for chapter prose.

    lines: list[str] = []

    # Section 1 — Header.
    lines.append(f"In memory of {prot.name}")
    lines.append(f"Lifespan: {span}  ({years} years)")
    lines.append(f"Cause: {cause}")
    lines.append(f"Era: seed {world.seed}, world year {world.current_year}")
    lines.append("")

    # Section 2 — Vital arc.
    spark = vital_sparkline(results)
    if spark:
        lines.append("Vital arc (year-by-year vitality):")
        lines.append(f"  {spark}")
    else:
        lines.append("Vital arc: —")
    lines.append("")

    # Section 3 — Chapters (5 eras). Even an era whose age band falls
    # entirely outside the lifespan emits its lead + null-result line so
    # the structure stays predictable across run lengths.
    lines.append("Chapters:")
    for era_key, _lo, _hi in ERA_BOUNDS:
        start, end = era_year_range(prot.birth_year, end_year, era_key)
        # Skip eras the protagonist did not reach (start == end means the
        # age band fell past death year).
        label = ERA_LABELS[era_key]
        if start == end:
            lines.append(f"  • {label}: did not live to see it.")
            continue
        summary = weaver.chapter_summary(world, (era_key, start, end))
        lines.append(f"  • {label}: {summary}")
    lines.append("")

    # Section 4 — Top relationships by salience.
    rels = top_relationships_by_salience(world, limit=5)
    lines.append("Closest ties (by salience):")
    if rels:
        for name, aff, trust, sal in rels:
            lines.append(
                f"  • {name}  — salience {sal:.1f}, affection {aff:+.0f}, trust {trust:.0f}"
            )
    else:
        lines.append("  —")
    lines.append("")

    # Section 5 — Earned ribbons.
    ribbons = _evaluate_ribbons(world, peak_vitality)
    lines.append("Earned ribbons:")
    if ribbons:
        for rib in ribbons:
            lines.append(f"  ★ {rib.title} — {rib.description}")
    else:
        lines.append("  —")
    lines.append("")

    # Section 6 — Final reflection (2 sentences).
    lines.append("Final reflection:")
    lines.append(f"  {weaver.final_reflection(world)}")

    return "\n".join(lines)


def _export_memoir(
    world: WorldState,
    results: list[YearResult],
    peak_vitality: float,
    out_dir: Path | None = None,
) -> Path:
    """Write the postmortem text to ``reports/memoir_<protagonist>.txt``.

    Caller can override the directory (used by tests). The protagonist's
    id is appended so re-running with the same name in a continuing
    world doesn't clobber prior memoirs.
    """
    if out_dir is None:
        # Project-root-relative reports/ — mirrors the rest of the repo.
        out_dir = Path(__file__).resolve().parents[4] / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    prot = world.protagonist()
    safe_name = prot.name.lower().replace(" ", "_")
    path = out_dir / f"memoir_{safe_name}_{prot.id}.txt"
    path.write_text(render_postmortem_text(world, results, peak_vitality))
    return path


class PostmortemScreen(ModalScreen[str | None]):
    """End-of-life summary modal — rich multi-section layout.

    Returns the chosen child id when the operator picks a "Continue
    as ..." button (or hits ``c`` with at least one eligible child), or
    ``None`` for quit / export / close (all of which leave the
    protagonist unchanged).
    """

    BINDINGS = [
        Binding("escape", "close", "Close", show=True),
        Binding("q", "close", "Quit", show=True),
        Binding("c", "continue_child", "Continue as child", show=True),
        Binding("e", "export_memoir", "Export memoir", show=True),
    ]

    DEFAULT_CSS = """
    PostmortemScreen {
        align: center middle;
    }

    #postmortem-box {
        width: 86;
        max-width: 98%;
        background: #0f0c1a;
        border: round #c25b5b;
        padding: 1 2;
    }

    #postmortem-title {
        color: #c5a26f;
        text-style: bold;
        padding-bottom: 1;
    }

    #postmortem-body {
        color: #e8e1d0;
        padding-bottom: 1;
    }

    #postmortem-footer {
        color: #a89cd9;
        text-style: bold;
    }

    #postmortem-box Button {
        width: 100%;
        margin: 0 0 1 0;
    }
    """

    def __init__(
        self,
        world: WorldState,
        results: list[YearResult],
        peak_vitality: float,
        *,
        read_only: bool = False,
    ) -> None:
        super().__init__()
        self.world = world
        self.results = results
        self.peak_vitality = peak_vitality
        # Read-only mode (e.g. god-view) suppresses the "continue as
        # child" affordance: god-view is for browsing saved lives, not
        # forking lineage. Memoir export is still allowed — it doesn't
        # mutate state.
        self.read_only = read_only
        # Snapshot eligible children at compose time so the button list
        # is stable for the lifetime of the modal even if the underlying
        # world is mutated later (defensive). Read-only mode short-circuits
        # to an empty list so neither the buttons nor the keybinding fire.
        self._continue_candidates: list = (
            [] if read_only else living_children_of_protagonist(world)
        )
        # Pre-render the body text so compose() stays declarative and a
        # render exception is raised once, here, with a clear stack.
        self._body_text = render_postmortem_text(world, results, peak_vitality)

    def compose(self) -> ComposeResult:
        with Vertical(id="postmortem-box"):
            yield Static(
                f"In memory of {self.world.protagonist().name}",
                id="postmortem-title",
            )
            yield Static(self._body_text, id="postmortem-body")
            # Continue-as-child buttons — one per eligible living child.
            # Each button id encodes the child index so on_button_pressed
            # can round-trip without re-querying the world.
            for idx, child in enumerate(self._continue_candidates):
                age = self.world.current_year - child.birth_year
                yield Button(
                    f"[C] Continue as {child.name} (age {age})",
                    id=f"continue-{idx}",
                )
            footer_text = (
                "[E] export memoir   [Q] back"
                if self.read_only
                else "[C] continue as child   [E] export memoir   [Q] quit"
            )
            yield Static(footer_text, id="postmortem-footer")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if not btn_id.startswith("continue-"):
            return
        try:
            idx = int(btn_id.removeprefix("continue-"))
        except ValueError:
            return
        if idx < 0 or idx >= len(self._continue_candidates):
            return
        self.dismiss(self._continue_candidates[idx].id)

    def action_close(self) -> None:
        self.dismiss(None)

    def action_continue_child(self) -> None:
        """Keyboard fast-path for the first eligible child.

        No-op when no children are available; the operator can still hit
        Q to quit. Matches the button click semantics for child[0].
        """
        if not self._continue_candidates:
            return
        self.dismiss(self._continue_candidates[0].id)

    def action_export_memoir(self) -> None:
        """Write a Markdown memoir to <data_dir>/exports/ and stay on the screen.

        Export is non-destructive (no protagonist change) so we don't
        dismiss; the operator can still then pick continue / quit. Any
        write failure is suppressed — the postmortem must not crash on
        a read-only filesystem.

        Routes through ``aetherweave.exporters.export_memoir`` so the
        TUI and CLI emit identical artifacts. The legacy plain-text
        memoir is still useful as a screen-readable snapshot, so it's
        retained alongside the markdown export.
        """
        from aetherweave.exporters import export_memoir
        from aetherweave.persistence.store import get_data_dir
        try:
            _export_memoir(self.world, self.results, self.peak_vitality)
            out_path = get_data_dir() / "exports" / (
                f"{self.world.protagonist().id}_memoir.md"
            )
            export_memoir(self.world, out_path)
        except OSError:
            return
