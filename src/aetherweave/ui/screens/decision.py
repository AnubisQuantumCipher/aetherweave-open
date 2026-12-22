"""
Decision modal screen.

Presents a small, context-aware menu of ActionIntent choices for the year.
Pure UI: no rules / RNG / persistence. The caller (app) runs the intent
through the Director once the modal dismisses with a result.

derive_options() is a pure helper so tests can exercise it without booting
a Textual App.
"""
from __future__ import annotations

import contextlib

from rich.markup import escape
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static

from aetherweave.llm import LLMClient
from aetherweave.models import ActionIntent, WorldState

# Sentinel + derive_options live in the headless core so non-Textual
# frontends (the MCP server, future web clients) can reuse them without
# pulling Textual at import time. Re-exported here as ``_CUSTOM_SENTINEL``
# for backward compat with this module's existing callers.
from aetherweave.simulation.actions import CUSTOM_SENTINEL as _CUSTOM_SENTINEL
from aetherweave.simulation.actions import derive_options as derive_options  # re-export


class DecisionScreen(ModalScreen[ActionIntent | None]):
    """Modal that returns an ActionIntent (or None on dismiss)."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=True),
        # Number-key shortcuts pick a numbered option directly. The "0" /
        # "c" keys jump straight to the Custom... escape hatch which lives
        # at the bottom of the menu and was otherwise a Tab-chain away —
        # the user-reported "Custom... hard to select from keyboard" bug.
        Binding("1", "pick(0)", "Option 1", show=False),
        Binding("2", "pick(1)", "Option 2", show=False),
        Binding("3", "pick(2)", "Option 3", show=False),
        Binding("4", "pick(3)", "Option 4", show=False),
        Binding("5", "pick(4)", "Option 5", show=False),
        Binding("0", "pick_custom", "Custom", show=True),
        Binding("c", "pick_custom", "Custom", show=False),
    ]

    DEFAULT_CSS = """
    DecisionScreen {
        align: center middle;
    }

    #decision-box {
        width: 60;
        max-width: 90%;
        background: #0f0c1a;
        border: round #c5a26f;
        padding: 1 2;
    }

    #decision-title {
        color: #c5a26f;
        text-style: bold;
        padding-bottom: 1;
    }

    #decision-box Button {
        width: 100%;
        margin: 0 0 1 0;
    }

    #decision-input {
        margin-top: 1;
    }

    #decision-preview {
        color: #c5a26f;
        padding-top: 1;
    }
    """

    def __init__(
        self,
        world: WorldState,
        age: int,
        *,
        llm: LLMClient | None = None,
    ) -> None:
        super().__init__()
        self.world = world
        self.age = age
        # Optional LLM overlay for free-text intent parsing. None means
        # rules-only — the parser remains usable either way.
        self.llm = llm
        future = world.model_copy(deep=True) if world.schema_version == 1 else world
        if future is not world:
            future.schema_version = 2
        self.options = derive_options(future, age)
        # Set to True once we've swapped the button list for the Input field
        # so the cancel binding knows which surface is live.
        self._custom_active = False
        # Holds the most recent parsed intent so on_input_submitted dismisses
        # with exactly what the operator saw in the preview.
        self._previewed_intent: ActionIntent | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="decision-box"):
            yield Static(
                f"What will you do at age {self.age}?",
                id="decision-title",
            )
            for idx, opt in enumerate(self.options):
                label = "Custom..." if opt.description == _CUSTOM_SENTINEL else opt.description
                # Button id encodes the option index so on_button_pressed can
                # look up the original ActionIntent without re-deriving.
                yield Button(label, id=f"opt-{idx}")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if not btn_id.startswith("opt-"):
            return
        try:
            idx = int(btn_id.removeprefix("opt-"))
        except ValueError:
            return
        if idx < 0 or idx >= len(self.options):
            return
        chosen = self.options[idx]
        if chosen.description == _CUSTOM_SENTINEL:
            await self._activate_custom_input()
            return
        self.dismiss(chosen)

    async def _activate_custom_input(self) -> None:
        """Replace the button menu with a free-text Input prompt + live preview.

        ``Widget.remove()`` is async — it schedules removal and returns an
        ``AwaitRemove`` awaitable. The previous implementation fired
        ``child.remove()`` synchronously and then mounted a fresh
        ``#decision-title`` Label immediately, so the original Static
        with that id was still in the DOM when the mount ran. That raised
        ``DuplicateIds: decision-title`` and crashed the modal. Fix:
        ``await`` the child removals inside a ``box.batch()`` block so the
        old subtree is gone before the new widgets mount.
        """
        box = self.query_one("#decision-box", Vertical)
        async with box.batch():
            # Remove existing title + buttons in one batched pass so the
            # DOM is clean before any new id-bearing widget is mounted.
            await box.remove_children()
            await box.mount(Label("Select an exact offered category or label:", id="decision-title"))
            await box.mount(Input(placeholder="e.g. family", id="decision-input"))
            # Small preview line below the input. Reactivity is driven by
            # on_input_changed below; the initial render is intentionally
            # empty so the operator sees the preview appear as they type.
            await box.mount(Static("", id="decision-preview"))
        self._custom_active = True
        # If focusing fails (shouldn't, but defensive in headless tests)
        # the user can still type — focus is convenience, not correctness.
        with contextlib.suppress(Exception):
            self.query_one("#decision-input", Input).focus()

    def _render_preview(self, text: str) -> None:
        """Parse ``text`` and update the preview Static in-place.

        Empty text clears the preview rather than rendering "custom /
        1.0 / no targets" — keeps the modal quiet until the operator
        actually starts typing.
        """
        preview = self.query_one("#decision-preview", Static)
        stripped = (text or "").strip()
        if not stripped:
            self._previewed_intent = None
            preview.update("")
            return
        # Ordinary play does not map arbitrary prose to an irreversible
        # action. An exact offered label or category is a valid selection.
        candidate = [opt for opt in self.options
                     if opt.description != _CUSTOM_SENTINEL and
                     stripped.casefold() in {opt.category.casefold(), opt.description.casefold()}]
        self._previewed_intent = candidate[0] if len(candidate) == 1 else None
        if self._previewed_intent is None:
            preview.update("No exact eligible choice. Type its label or category, or Esc to cancel. No time will advance.")
        else:
            preview.update(escape(f"Selected: {self._previewed_intent.description}. Enter commits one year."))

    def on_input_changed(self, event: Input.Changed) -> None:
        # Only the custom-mode Input exists during this phase; an id
        # guard keeps us safe if more inputs are ever mounted.
        if (event.input.id or "") != "decision-input":
            return
        with contextlib.suppress(Exception):
            self._render_preview(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = (event.value or "").strip()
        if not text:
            # Empty submission = dismiss with no choice; don't lock the user
            # in a custom-input dead end.
            self.dismiss(None)
            return
        # Prefer the previewed intent so the operator's confirm matches
        # what they saw on screen. Fall back to a fresh parse if the
        # preview never rendered (e.g. submit-without-change in tests).
        self._render_preview(text)
        if self._previewed_intent is None:
            return
        self.dismiss(self._previewed_intent)

    def action_cancel(self) -> None:
        self.dismiss(None)

    async def action_pick(self, idx: int) -> None:
        """Number-key handler: pick the Nth option by index (1-5 → 0-4).

        Re-entrant safety: if the operator already activated the custom
        input surface, ignore the digit so they can type "1" into the
        text field without re-triggering the menu.
        """
        if self._custom_active:
            return
        if idx < 0 or idx >= len(self.options):
            return
        chosen = self.options[idx]
        if chosen.description == _CUSTOM_SENTINEL:
            await self._activate_custom_input()
            return
        self.dismiss(chosen)

    async def action_pick_custom(self) -> None:
        """0 / c shortcut: jump straight to the free-text custom input
        regardless of which slot Custom... occupies in the menu. The
        Custom... button is always at the END of derive_options, so we
        look it up by sentinel rather than by index.
        """
        if self._custom_active:
            return
        for opt in self.options:
            if opt.description == _CUSTOM_SENTINEL:
                await self._activate_custom_input()
                return
