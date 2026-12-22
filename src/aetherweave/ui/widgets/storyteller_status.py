"""StorytellerStatus — footer indicator for the active Director + tension.

Renders a single-line summary like ``Director: Cassandra | tension +0.42``.
The render function is **pure** — no Textual, no Rich — so unit tests can
assert on the string directly. The widget body is a thin Static that calls
``self.update(render_storyteller(name, tension))`` from ``update_state``.

The tension dict is the simulator's runtime view; we read a single ``value``
key and tolerate missing/non-numeric entries by collapsing to ``0.0``. The
widget is a viewer, not a validator — shape policing belongs upstream.
"""
from __future__ import annotations

from typing import Any

from textual.widgets import Static


def _coerce_tension(tension: dict[str, Any]) -> float:
    raw = tension.get("value", 0.0)
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    return 0.0


def render_storyteller(name: str, tension: dict[str, Any]) -> str:
    """Render the storyteller footer line.

    Args:
        name: Active Director display name. Empty/whitespace collapses to
            ``"(none)"`` so the footer never shows a bare ``Director:``.
        tension: Runtime tension view. The ``value`` key is read as a
            float; missing or non-numeric values render as ``+0.00``.

    Returns:
        One line, e.g. ``"Director: Cassandra | tension +0.42"``. The
        tension is always signed to two decimals so the sign-bit reads at
        a glance even when the value is near zero.
    """
    display = name.strip() if name and name.strip() else "(none)"
    value = _coerce_tension(tension)
    return f"Director: {display} | tension {value:+.2f}"


class StorytellerStatus(Static):
    """Footer Static showing the active Director and current tension."""

    def update_state(self, name: str, tension: dict[str, Any]) -> None:
        self.update(render_storyteller(name, tension))
