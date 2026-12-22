"""ContextTabs — right-rail Aspirations / Skills / Ribbons summary.

The decision screen's right rail surfaces three slow-moving context bands:

* Aspirations — long-arc personal goals from ``AspirationAgent``.
* Skills — the protagonist's skill ladder (highest first).
* Ribbons — lifetime achievement progress as ``N / M``.

Each band has a **pure** render function that turns a plain in-memory
shape (list, dict, or two ints) into a multi-line string. The widget
itself is a thin Textual ``TabbedContent`` that owns three ``Static``
panes and calls the pure renderers when its reactive payloads change.
Tests assert on the pure strings; the widget body is exercised by the
screens-level tests.

Inputs are duck-typed on purpose: an aspiration may arrive as an
``Aspiration`` Pydantic model, a plain dict, or any object exposing
``.title`` / ``.progress`` / ``.achieved``. The renderers read what
they need and degrade gracefully on missing fields rather than
ValueError'ing in the middle of a render pass — the dashboard is a
viewer, not a validator.
"""
from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.reactive import reactive
from textual.widgets import Static, TabbedContent, TabPane


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Read ``key`` from a dict or an attribute from an object."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _progress_bar(progress: float, width: int = 10) -> str:
    """Render a fixed-width ASCII progress bar for ``progress`` in [0, 1]."""
    if progress < 0.0:
        progress = 0.0
    if progress > 1.0:
        progress = 1.0
    filled = int(round(progress * width))
    return "[" + ("#" * filled) + ("-" * (width - filled)) + "]"


def render_aspirations(aspirations: list) -> str:
    """Render the Aspirations tab body.

    Args:
        aspirations: iterable of ``Aspiration``-shaped entries. Each
            entry must expose ``title``; ``progress`` (float in [0, 1])
            and ``achieved`` (bool) are read when present.

    Returns:
        A multi-line string. Empty input collapses to a single
        placeholder line so the pane never paints blank.
    """
    if not aspirations:
        return "(no aspirations)"

    lines: list[str] = []
    for entry in aspirations:
        title = str(_get(entry, "title", "(untitled)"))
        progress = float(_get(entry, "progress", 0.0) or 0.0)
        achieved = bool(_get(entry, "achieved", False))
        marker = "*" if achieved else " "
        bar = _progress_bar(progress)
        lines.append(f"{marker} {bar} {title}")
    return "\n".join(lines)


def render_skills(skills: dict) -> str:
    """Render the Skills tab body, sorted descending by level.

    Args:
        skills: mapping of ``skill_name -> level``. ``level`` may be a
            float (the legacy ``Character.skills`` surface) or any
            object exposing ``.level`` (the richer ``SkillProgress``
            surface). Both are accepted.

    Returns:
        A multi-line string, one ``name  level`` row per skill, sorted
        by level descending then by name ascending for stable output.
    """
    if not skills:
        return "(no skills)"

    rows: list[tuple[str, float]] = []
    for name, value in skills.items():
        if hasattr(value, "level") and not isinstance(value, (int, float)):
            level = float(value.level)
        else:
            level = float(value)
        rows.append((str(name), level))

    rows.sort(key=lambda row: (-row[1], row[0]))
    return "\n".join(f"{name:<16} {level:>5.2f}" for name, level in rows)


def render_ribbons_progress(earned: int, total: int) -> str:
    """Render the Ribbons tab body as an ``earned / total`` summary.

    Args:
        earned: count of ribbons attained.
        total: count of ribbons in the catalog.

    Returns:
        A short string ``"earned / total  [###-------]"``. Always
        non-empty, even when ``total`` is zero (no division-by-zero).
    """
    earned = max(0, int(earned))
    total = max(0, int(total))
    if total == 0:
        return f"{earned} / 0  (no catalog loaded)"
    if earned > total:
        earned = total
    bar = _progress_bar(earned / total)
    return f"{earned} / {total}  {bar}"


class ContextTabs(TabbedContent):
    """Tabbed right-rail context panel for Aspirations / Skills / Ribbons."""

    aspirations: reactive[list] = reactive(list, recompose=False)
    skills: reactive[dict] = reactive(dict, recompose=False)
    ribbons_earned: reactive[int] = reactive(0)
    ribbons_total: reactive[int] = reactive(0)

    def compose(self) -> ComposeResult:
        with TabPane("Aspirations", id="ctx-aspirations"):
            yield Static(
                render_aspirations(list(self.aspirations)),
                id="ctx-aspirations-body",
            )
        with TabPane("Skills", id="ctx-skills"):
            yield Static(
                render_skills(dict(self.skills)),
                id="ctx-skills-body",
            )
        with TabPane("Ribbons", id="ctx-ribbons"):
            yield Static(
                render_ribbons_progress(self.ribbons_earned, self.ribbons_total),
                id="ctx-ribbons-body",
            )

    def watch_aspirations(self, value: list) -> None:
        self._safe_update("#ctx-aspirations-body", render_aspirations(list(value)))

    def watch_skills(self, value: dict) -> None:
        self._safe_update("#ctx-skills-body", render_skills(dict(value)))

    def watch_ribbons_earned(self, value: int) -> None:
        self._refresh_ribbons()

    def watch_ribbons_total(self, value: int) -> None:
        self._refresh_ribbons()

    def _refresh_ribbons(self) -> None:
        self._safe_update(
            "#ctx-ribbons-body",
            render_ribbons_progress(self.ribbons_earned, self.ribbons_total),
        )

    def _safe_update(self, selector: str, body: str) -> None:
        # Reactives fire on the initial default-value transition before
        # compose() has run; the inner Static doesn't exist yet. Compose
        # reads the current reactive value, so skipping here is correct.
        if not self.is_mounted:
            return
        self.query_one(selector, Static).update(body)


__all__ = [
    "ContextTabs",
    "render_aspirations",
    "render_skills",
    "render_ribbons_progress",
]
