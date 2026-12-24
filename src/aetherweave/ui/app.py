"""
AetherWeave Textual TUI (Phase 1 foundation).

Live dashboard that can step years using the real (minimal) Director + pure rules engine.
Beautiful dark theme, reactive updates, menu + custom action stubs.

This is deliberately a strong vertical slice: you can launch it, step a life, see
vitality/career drift, events, and narrative evolve in real time. Decision modal
and postmortem screens live in aetherweave.ui.screens.
"""
from __future__ import annotations

import textwrap

from rich.markup import escape
from textual.app import App, ComposeResult
from textual.command import DiscoveryHit, Hit, Hits, Provider
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Static, TextArea

from aetherweave.llm import LLMClient, get_client
from aetherweave.models import ActionIntent, WorldState, YearResult
from aetherweave.persistence import SaveError, save_world
from aetherweave.simulation import (
    Director,
    continue_as_child,
    create_initial_world,
    default_director,
)
from aetherweave.agents import AchievementNotifierAgent
from aetherweave.ui.screens import DecisionScreen, PostmortemScreen
from aetherweave.ui.widgets import (
    AchievementToast,
    ContextTabs,
    FameSparkline,
    LifeSparkline,
    OceanRadar,
    StorytellerStatus,
)


# Game-native command palette entries. Kept as a module-level tuple so the
# Provider below stays declarative and tests can assert on the catalog
# without instantiating an App / Provider pair.
#
# (name, action, help_text). The action is the App-level action name
# (so "step" -> AetherWeaveApp.action_step). Help text shows in the
# palette and doubles as the discovery (empty-query) prompt subtitle.
_GAME_COMMANDS: tuple[tuple[str, str, str], ...] = (
    ("Step 1 year", "step", "Advance the simulation by a single year (S)."),
    ("Fast-forward 5 years", "fast", "Run 5 years in a row, stopping early on death (F)."),
    ("Custom action…", "custom", "Open the decision modal to author a free-text action (C)."),
    ("Quit", "quit", "Autosave and exit AetherWeave (Q)."),
)


def _log_preview(text: str, max_chars: int) -> str:
    """Trim ``text`` to ``max_chars`` without slicing through a word.

    Plain ``text[:N]`` lopped narrative lines mid-word (the visible
    "the sta…", "Stea…", "wit…" clip in fast-forward log entries).
    textwrap.shorten honors word boundaries and appends an ellipsis
    when truncation actually happens.
    """
    flat = " ".join(text.split())  # collapse internal newlines/runs
    if len(flat) <= max_chars:
        return flat
    return textwrap.shorten(flat, width=max_chars, placeholder="…")


class GameCommandProvider(Provider):
    """Surface AetherWeave's game-native actions in the command palette.

    Textual's default palette only ships system commands (Keys, Maximize,
    Quit, Screenshot, Theme). The keybindings (S/F/C) are discoverable
    in the footer but invisible to a ^P-first operator. This provider
    yields the same actions the bindings invoke so palette search hits
    "step", "fast", "custom", etc.

    Discovery (empty-query) yields all four entries in BINDINGS order
    so first-time users see the whole vocabulary up front.
    """

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query)
        app = self.app
        for name, action, help_text in _GAME_COMMANDS:
            score = matcher.match(name)
            if score > 0:
                yield Hit(
                    score,
                    matcher.highlight(name),
                    lambda action=action: app.run_action(action),
                    text=name,
                    help=help_text,
                )

    async def discover(self) -> Hits:
        app = self.app
        for name, action, help_text in _GAME_COMMANDS:
            yield DiscoveryHit(
                name,
                lambda action=action: app.run_action(action),
                text=name,
                help=help_text,
            )


class AetherWeaveApp(App):
    """Main TUI application."""

    CSS_PATH = "theme.css"
    TITLE = "AetherWeave"
    SUB_TITLE = "Sovereign Life Simulator"

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("s", "step", "Step 1y"),
        ("f", "fast", "Fast 5y"),
        ("c", "custom", "Custom Action"),
    ]

    # Extend the default command-palette providers with our game-native
    # one so ^P surfaces Step/Fast/Custom alongside the Textual built-ins.
    COMMANDS = App.COMMANDS | {GameCommandProvider}

    def __init__(self, seed: int = 1729, life_id: str | None = None) -> None:
        super().__init__()
        self.seed = seed
        # When the CLI loaded this app via `play <id>`, pin the id so
        # autosaves on quit/postmortem update the same life rather than
        # minting a sibling. Stays None for `new` / demo paths so the
        # first save mints a fresh id from seed+timestamp.
        self.life_id: str | None = life_id
        self.world: WorldState = create_initial_world(seed, canonical_money=True)
        self.director: Director = default_director(self.world)
        # NullLLM by default — get_client() honors AETHERWEAVE_LLM env
        # selection and falls back gracefully when the optional path
        # is unavailable. The intent parser tolerates either case.
        self.llm: LLMClient = get_client(self.world)
        self.year_results: list[YearResult] = []
        # Tracks the highest vitality observed across this run. Postmortem
        # reads this rather than recomputing — once the protagonist is dead
        # the current value is whatever the death tick left it at.
        self.peak_vitality: float = self.world.protagonist().health.vitality
        # One-shot guard so we don't push the postmortem twice if the user
        # steps again after death (e.g. mashes S).
        self._postmortem_shown: bool = False
        # Last save outcome so ``run_tui`` can print a parting line on
        # exit when the in-TUI log has already been torn down.
        self._last_save_error: str | None = None
        # Per-year time series for the dashboard sparklines. We snapshot
        # vitality / stress / fame on every YearResult so the widgets can
        # paint against a stable history even after the protagonist dies.
        self._vitality_history: list[tuple[int, float]] = []
        self._stress_history: list[tuple[int, float]] = []
        self._fame_history: list[tuple[int, float]] = []

    def _log(self, msg: str) -> None:
        """Append ``msg`` to the in-app log widget, tolerating early mount."""
        try:
            log = self.query_one("#log", TextArea)
        except Exception:
            return
        log.text = (log.text or "") + msg

    def _append_log(self, line: str) -> None:
        """Append a year-line to the log with a leading newline. Convenience
        wrapper around :meth:`_log` for the action handlers."""
        self._log("\n" + line)

    def _safe_autosave(self, *, context: str) -> None:
        """Autosave the current world, surfacing failures to the log.

        Replaces the prior ``contextlib.suppress(Exception)`` swallow so
        a chmod-000 lives dir, a full disk, or a manifest write failure
        is visible in the TUI log instead of evaporating silently.

        ``context`` is a short tag (``quit``, ``postmortem``, ``continue``)
        that gets stamped into the log line so the operator can tell
        which save attempt failed.
        """
        try:
            path = save_world(self.world, life_id=self.life_id)
        except SaveError as e:
            self._last_save_error = (
                f"[save:{context}] FAILED — {e.cause} at {e.path}. "
                f"Progress NOT persisted or durability uncertain. Reload before retrying an uncertain save."
            )
            self._log("\n" + self._last_save_error)
            return
        # If we minted a fresh id (first save on a brand-new life), pin
        # it so subsequent saves in the same session update it in place
        # rather than spawning yet another sibling on every quit.
        if self.life_id is None:
            self.life_id = path.stem
        self._last_save_error = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="left"):
                yield Static("🜁 AETHERWEAVE", id="portrait")
                yield Static(id="essence")
                yield OceanRadar(id="ocean-radar")
            with Vertical(id="center"):
                yield Static(id="vitals")
                yield Static(id="narrative", classes="narrative")
                yield LifeSparkline(id="sparkline-vitality")
                yield LifeSparkline(id="sparkline-stress")
                yield FameSparkline(id="sparkline-fame")
            with Vertical(id="right"):
                yield Static(id="context")
                yield ContextTabs(id="context-tabs")
        yield TextArea(id="log", read_only=True)
        # Hidden by default — show() fires only when an achievement-tagged
        # event lands this tick.
        yield AchievementToast("", id="achievement-toast")
        yield StorytellerStatus(id="storyteller-status")
        yield Footer()

    def on_mount(self) -> None:
        self.refresh_dashboard()
        self.query_one("#log", TextArea).text = "Welcome to the Weave. Press S to step a year.\n"

    def refresh_dashboard(self) -> None:
        prot = self.world.protagonist()
        age = self.world.current_year - prot.birth_year

        portrait = self.query_one("#portrait", Static)
        portrait.update(
            f"[b]{prot.name}[/b]\n"
            f"Age {age} • Year {self.world.current_year}\n"
            f"Seed {self.world.seed} • {self.world.protagonist().location_id}"
        )

        vitals = self.query_one("#vitals", Static)
        vitals.update(
            f"Vitality: {prot.health.vitality:.0f}\n"
            f"Mental:   {prot.health.mental_stability:.0f}\n"
            f"Stress:   {prot.health.stress_load*100:.0f}%\n"
            f"Career:   {prot.career.current_occupation.title if prot.career.current_occupation else '—'}\n"
            f"Econ:     {self.world.world_econ_mood:+.2f}"
        )

        essence = self.query_one("#essence", Static)
        essence.update(
            f"Openness {prot.traits.openness:+.1f}  Cons {prot.traits.conscientiousness:+.1f}\n"
            f"Risk {prot.traits.risk_tolerance:+.1f}"
        )

        narr = self.query_one("#narrative", Static)
        if self.year_results:
            narr.update(escape(self.year_results[-1].narrative))
        else:
            narr.update("The story begins...")

        # OCEAN radar — projected to [0,1] tuple via the trait helper.
        # Assigning the reactive triggers ``watch_values`` which repaints.
        radar = self.query_one("#ocean-radar", OceanRadar)
        radar.values = prot.traits.to_ocean_unit()

        # Sparklines — feed the full (year, value) series each refresh
        # so the canvas stays consistent with whatever history we have.
        vitality_line = self.query_one("#sparkline-vitality", LifeSparkline)
        vitality_line.update_history(self._vitality_history)
        stress_line = self.query_one("#sparkline-stress", LifeSparkline)
        stress_line.update_history(self._stress_history)
        fame_line = self.query_one("#sparkline-fame", FameSparkline)
        fame_line.update_history(self._fame_history)

        # Context rail tabs — aspirations + skills + ribbons progress.
        # Ribbons total comes from the achievement notifier agent's
        # catalog; earned is the size of its per-run notified set.
        tabs = self.query_one("#context-tabs", ContextTabs)
        tabs.aspirations = list(prot.aspirations)
        tabs.skills = dict(prot.skills)
        notifier = next(
            (a for a in self.director.agents if isinstance(a, AchievementNotifierAgent)),
            None,
        )
        if notifier is not None:
            # SSOT rebuild moved the idempotency latch from notifier._notified
            # (transient set) to the persisted prot.earned_ribbons list.
            tabs.ribbons_earned = len(self.world.protagonist().earned_ribbons)
            tabs.ribbons_total = len(notifier._catalog)

        # Storyteller footer — name + intensity_bias shifted so the
        # neutral value lands at +0.00. The widget tolerates missing
        # ``value`` keys (collapses to 0.0); we synthesize one so the
        # tension reading is meaningful at a glance.
        bias = dict(self.world.storyteller_bias)
        bias["value"] = float(bias.get("intensity_bias", 1.0)) - 1.0
        status = self.query_one("#storyteller-status", StorytellerStatus)
        status.update_state(
            getattr(self.director.storyteller, "name", ""),
            bias,
        )

    def _track_peak_vitality(self) -> None:
        v = self.world.protagonist().health.vitality
        if v > self.peak_vitality:
            self.peak_vitality = v

    def _handle_year_result(self, res: YearResult) -> None:
        """Common post-step bookkeeping: peak tracking + death handling."""
        self.year_results.append(res)
        self._track_peak_vitality()
        # Snapshot current health into the sparkline series. Stress is
        # stored as a 0..100 % so both widgets share a single scale.
        prot = self.world.protagonist()
        health = prot.health
        self._vitality_history.append((res.year, health.vitality))
        self._stress_history.append((res.year, health.stress_load * 100.0))
        self._fame_history.append((res.year, prot.fame_score))
        # Surface ribbon attainment as a brief toast. We pop only the
        # first achievement-tagged event this year — multiple in one tick
        # is rare and the toast is a one-shot indicator, not a queue.
        for ev in res.events:
            if "achievement" in ev.tags:
                toast = self.query_one("#achievement-toast", AchievementToast)
                toast.show(ev.title, ev.description[:80])
                break
        if res.death_occurred and not self._postmortem_shown:
            self._postmortem_shown = True
            # Autosave BEFORE the modal mounts so the run isn't lost if
            # the user dismisses + quits immediately. Failures land in
            # the log instead of being swallowed.
            self._safe_autosave(context="postmortem")
            self.push_screen(
                PostmortemScreen(
                    world=self.world,
                    results=self.year_results,
                    peak_vitality=self.peak_vitality,
                ),
                self._after_postmortem,
            )

    def _after_postmortem(self, chosen_child_id: str | None) -> None:
        """Callback invoked when the postmortem modal dismisses.

        ``None`` = operator closed without picking a child; do nothing.
        Otherwise reseat the world onto the chosen child via
        ``continue_as_child``, reset the per-run UI bookkeeping
        (postmortem guard, peak vitality), rebuild the Director so the
        agent set sees the new protagonist, and refresh the dashboard.
        """
        if chosen_child_id is None:
            return
        try:
            continue_as_child(self.world, chosen_child_id)
        except ValueError:
            # Defensive — the modal only offers eligible ids, but if the
            # world drifted out from under us (e.g. the child died this
            # very tick), surface the error in the log rather than crash.
            log = self.query_one("#log", TextArea)
            log.text = (log.text or "") + (
                f"\n[Continue] could not continue as {chosen_child_id} — skipped."
            )
            return
        # Fresh Director for the new protagonist; the agent set reads
        # ``world.protagonist()`` each tick so a swap is enough.
        self.director = default_director(self.world)
        # Reset run-level UI state so the new life starts clean.
        self._postmortem_shown = False
        self.peak_vitality = self.world.protagonist().health.vitality
        self._vitality_history = []
        self._stress_history = []
        self._fame_history = []
        # The continued life is a *new* identity — drop the pinned id so
        # the autosave mints a fresh one rather than overwriting the
        # deceased protagonist's snapshot. The next ``_safe_autosave``
        # call will re-pin to the freshly minted id.
        self.life_id = None
        self._safe_autosave(context="continue")
        new_prot = self.world.protagonist()
        log = self.query_one("#log", TextArea)
        log.text = (log.text or "") + (
            f"\n[Continue] Now playing as {new_prot.name} "
            f"(age {self.world.current_year - new_prot.birth_year})."
        )
        self.refresh_dashboard()

    def _run_confirmed_year(self, intent: ActionIntent | None = None) -> YearResult:
        # Existing v1 snapshots stay byte-identical on read. The next
        # explicit manual advance stages the revised future rules.
        if self.world.schema_version == 1:
            staged = self.world.model_copy(deep=True)
            staged.schema_version = 2
            candidate = default_director(staged)
            result = candidate.run_year(intent)
            self.world, self.director = staged, candidate
            return result
        return self.director.run_year(intent)

    def action_step(self) -> None:
        if self._postmortem_shown:
            return
        res = self._run_confirmed_year()
        self._append_log(f"{res.year}: {_log_preview(res.narrative, 110)}")
        self._handle_year_result(res)
        self.refresh_dashboard()
        if res.death_occurred:
            self.bell()

    def action_fast(self) -> None:
        if self._postmortem_shown:
            return
        for _ in range(5):
            res = self._run_confirmed_year()
            self._handle_year_result(res)
            if res.death_occurred:
                break
        last = self.year_results[-1].narrative
        self._append_log(f"... fast-forwarded 5 years (last: {_log_preview(last, 90)})")
        self.refresh_dashboard()

    def action_custom(self) -> None:
        if self._postmortem_shown:
            return
        prot = self.world.protagonist()
        age = self.world.current_year - prot.birth_year

        def _after_choice(intent: ActionIntent | None) -> None:
            # Dismissed without picking → no year advance, no penalty.
            if intent is None:
                return
            res = self._run_confirmed_year(intent)
            self._append_log(f"[Custom] {_log_preview(res.narrative, 110)}")
            self._handle_year_result(res)
            self.refresh_dashboard()

        self.push_screen(DecisionScreen(self.world, age, llm=self.llm), _after_choice)

    def action_quit(self) -> None:
        # Autosave so a run is never silently lost on quit. Failures land
        # in the log + a parting line printed after the TUI tears down.
        self._safe_autosave(context="quit")
        self.exit()


def run_tui(seed: int = 1729, life_id: str | None = None) -> None:
    """Entry for launching the TUI (will be wired to `aetherweave play`)."""
    app = AetherWeaveApp(seed=seed, life_id=life_id)
    app.run()
    # Surface a late save error after the TUI alt-screen has torn down so
    # the operator sees it in their terminal scrollback even if they
    # blew past the in-app log line.
    if app._last_save_error:
        print(app._last_save_error)


class GodViewApp(App):
    """Thin App wrapper that boots straight into the god-view browser.

    Kept separate from :class:`AetherWeaveApp` so launching god-view
    skips world creation, Director wiring, and the live dashboard —
    god-view is a read-only browser, not a play surface.
    """

    CSS_PATH = "theme.css"
    TITLE = "AetherWeave"
    SUB_TITLE = "God-view"

    def on_mount(self) -> None:
        # Lazy import to keep the screens package outside this module's
        # import-time graph; matches the pattern used elsewhere in the
        # TUI for screen pushes.
        from aetherweave.ui.screens import GodViewScreen
        self.push_screen(GodViewScreen())


def run_godview() -> None:
    """Entry for launching the god-view TUI (`aetherweave god`)."""
    GodViewApp().run()


if __name__ == "__main__":
    run_tui()
