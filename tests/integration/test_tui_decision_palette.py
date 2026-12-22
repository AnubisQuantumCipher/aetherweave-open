"""TUI integration tests for the custom-action modal + command palette.

Covers two regressions:

* DuplicateIds crash when the Custom button is pressed (issue #3).
  ``DecisionScreen._activate_custom_input`` used to fire
  ``child.remove()`` synchronously and then mount a new Label with the
  same ``id="decision-title"`` — the original Static was still in the
  DOM when the mount ran, so Textual raised ``DuplicateIds`` and the
  modal crashed. The fix awaits a batched ``remove_children`` before
  mounting.

* Command palette (^p) only listed Textual built-ins (issue #10).
  ``AetherWeaveApp`` now ships a ``GameCommandProvider`` that surfaces
  Step / Fast-forward / Custom action / Quit so the operator can
  discover the bindings through palette search instead of having to
  read the footer.
"""
from __future__ import annotations

import pytest
from textual.widgets import Input

from aetherweave.ui.app import (
    AetherWeaveApp,
    GameCommandProvider,
    _GAME_COMMANDS,
)
from aetherweave.ui.screens.decision import DecisionScreen, _CUSTOM_SENTINEL


pytestmark = pytest.mark.asyncio


async def test_custom_button_does_not_raise_duplicate_ids():
    """f, f, f, c, click Custom — the original crash path.

    Three fast-forwards make sure we aren't relying on first-tick
    pristine state. Then ``c`` opens the modal, and clicking the
    Custom option must swap the buttons for an Input without
    raising DuplicateIds.
    """
    app = AetherWeaveApp(seed=42)
    async with app.run_test() as pilot:
        await pilot.pause()
        for _ in range(3):
            await pilot.press("f")
            for _ in range(3):
                await pilot.pause()
        await pilot.press("c")
        for _ in range(3):
            await pilot.pause()

        screen = app.screen_stack[-1]
        assert isinstance(screen, DecisionScreen)

        custom_idx = next(
            i for i, opt in enumerate(screen.options)
            if opt.description == _CUSTOM_SENTINEL
        )
        await pilot.click(f"#opt-{custom_idx}")
        for _ in range(3):
            await pilot.pause()

        # The fix: the old #decision-title Static is gone before the
        # new Label with the same id mounts.
        titles = screen.query("#decision-title")
        assert len(titles) == 1, f"expected exactly 1 title, got {len(titles)}"
        inputs = screen.query(Input)
        assert len(inputs) == 1, f"expected exactly 1 input, got {len(inputs)}"
        assert screen._custom_active is True


async def test_palette_provider_discovers_game_commands():
    """Empty-query discovery yields every game-native action in BINDINGS order."""
    app = AetherWeaveApp(seed=42)
    async with app.run_test() as pilot:
        await pilot.pause()

        provider = GameCommandProvider(app.screen, None)
        hits = [hit async for hit in provider.discover()]
        names = [str(h.display) for h in hits]
        expected = [name for name, _, _ in _GAME_COMMANDS]
        assert names == expected, f"discovery order drift: got {names} expected {expected}"


@pytest.mark.parametrize(
    "query,expected_name",
    [
        ("step", "Step 1 year"),
        ("fast", "Fast-forward 5 years"),
        ("custom", "Custom action…"),
        ("quit", "Quit"),
    ],
)
async def test_palette_provider_search_matches_each_action(query: str, expected_name: str):
    """Each game-native binding is reachable via palette fuzzy search."""
    app = AetherWeaveApp(seed=42)
    async with app.run_test() as pilot:
        await pilot.pause()

        provider = GameCommandProvider(app.screen, None)
        hit_texts = [hit.text async for hit in provider.search(query)]
        assert expected_name in hit_texts, (
            f"palette search for {query!r} missed {expected_name!r}: {hit_texts}"
        )


async def test_palette_step_action_advances_year():
    """End-to-end: ^p, type 'step', press Enter — the simulation advances.

    This is the operator-visible behaviour the fix is for. If the
    palette callback didn't actually wire back to ``action_step``,
    the world year would stay put.
    """
    app = AetherWeaveApp(seed=42)
    async with app.run_test() as pilot:
        await pilot.pause()
        initial_year = app.world.current_year

        await pilot.press("ctrl+p")
        await pilot.pause()
        await pilot.press(*list("step"))
        for _ in range(5):
            await pilot.pause()
        await pilot.press("enter")
        for _ in range(5):
            await pilot.pause()

        assert app.world.current_year == initial_year + 1, (
            f"palette step did not advance year: "
            f"{initial_year} -> {app.world.current_year}"
        )


async def test_custom_keyboard_shortcut_activates_input_directly():
    """Pressing "0" (or "c") inside DecisionScreen jumps straight to the
    custom-text input without Tab-chaining through the menu — the
    operator-reported "Custom... hard to select from keyboard" path.
    """
    app = AetherWeaveApp(seed=42)
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("c")  # open DecisionScreen
        for _ in range(3):
            await pilot.pause()

        screen = app.screen_stack[-1]
        assert isinstance(screen, DecisionScreen)
        assert screen._custom_active is False

        await pilot.press("0")
        for _ in range(3):
            await pilot.pause()

        assert screen._custom_active is True, (
            "pressing 0 should jump directly to the Custom... input surface"
        )
        inputs = screen.query(Input)
        assert len(inputs) == 1, f"expected the input field to mount, got {len(inputs)}"


async def test_number_key_picks_menu_option():
    """Pressing "1" picks the first menu option and dismisses the screen."""
    app = AetherWeaveApp(seed=42)
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("c")  # open DecisionScreen
        for _ in range(3):
            await pilot.pause()

        screen = app.screen_stack[-1]
        assert isinstance(screen, DecisionScreen)
        expected = screen.options[0]

        await pilot.press("1")
        for _ in range(5):
            await pilot.pause()

        # Modal dismissed — screen stack returns to the main app.
        assert not isinstance(app.screen_stack[-1], DecisionScreen), (
            "pressing 1 should pick option 0 and dismiss the modal"
        )
        # The picked action propagated to the engine (year advanced once).
        # We can't compare to ActionIntent equality across the dismiss boundary,
        # but the option's category should now appear in the last YearResult.
        assert app.year_results, "stepping via shortcut should produce a YearResult"
        if expected.category not in ("custom",):
            # Verify the menu intent's category shows up in the recorded events.
            last_events = app.year_results[-1].events
            seen = any(
                expected.category in (e.tags or []) or expected.category == e.category
                for e in last_events
            )
            assert seen or app.year_results[-1].narrative, (
                f"option-1 keystroke didn't drive an event: {last_events!r}"
            )


async def test_palette_provider_does_not_replace_system_commands():
    """Adding GameCommandProvider must augment, not replace, the system providers.

    The system commands (Keys, Maximize, Quit, Screenshot, Theme)
    are part of Textual's expected palette surface and the BINDINGS
    footer doesn't fully replace them. Pin the union semantics so a
    future refactor can't silently drop them.
    """
    from textual.app import App as TextualApp, get_system_commands_provider

    assert GameCommandProvider in AetherWeaveApp.COMMANDS
    assert get_system_commands_provider in AetherWeaveApp.COMMANDS
    # The base App ships exactly one provider; we should have one more.
    assert len(AetherWeaveApp.COMMANDS) == len(TextualApp.COMMANDS) + 1


async def test_ambiguous_custom_prose_never_commits_but_exact_offered_label_does():
    app = AetherWeaveApp(seed=42)
    async with app.run_test() as pilot:
        await pilot.pause()
        year = app.world.current_year
        await pilot.press("c", "0")
        for _ in range(3):
            await pilot.pause()
        screen=app.screen_stack[-1]
        assert isinstance(screen,DecisionScreen)
        field=screen.query_one("#decision-input",Input)
        field.value="The clouds are unusually purple."
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert app.world.current_year==year
        assert app.screen_stack[-1] is screen
        field.value="family"
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert app.world.current_year==year+1
