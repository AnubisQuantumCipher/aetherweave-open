"""
AetherWeave CLI entrypoint.

Provides:
- `aetherweave` (or `python -m aetherweave.cli`): launches the TUI (default) or subcommands.
- `aetherweave new [--seed N]`: create a new life.
- `aetherweave play <life_id>`: resume/play a life in TUI.
- `aetherweave sim --years N --seed S [--lives K]`: headless simulation harness (for testing/balance).
- `aetherweave list`: list saved lives.
- `aetherweave --version`, `--help`.

The TUI, headless harness, strategy auditor, god-view browser, child-continuation,
memoir + diary + viz exports, and browser-preview launcher are all live.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from aetherweave import __version__
from aetherweave.models import ActionIntent, WorldState
from aetherweave.persistence import (
    LifeLockedError,
    SaveError,
    list_lives as list_saved,
    load_world,
    release_lock,
    save_world,
)
from aetherweave.simulation import (
    apply_challenge,
    continue_as_child,
    create_initial_world,
    get_challenge,
    list_challenge_ids,
    living_children_of_protagonist,
    run_years,
)


def _prompt_challenge_if_interactive():
    """Show a small numbered challenge selector when stdin is a TTY.

    Returns the chosen Challenge, or None if the operator skipped, the
    catalog failed to load, or stdin is not interactive (the headless
    `aetherweave sim` and `aetherweave new --seed N` paths bypass this
    entirely — they have their own surface). Kept in the CLI module so
    the TUI stays stdin-agnostic.
    """
    # Headless / piped input / CI — silently skip so test harnesses and
    # `aetherweave | tee log.txt` don't deadlock on a prompt.
    if not sys.stdin.isatty():
        return None
    try:
        from aetherweave.simulation import get_challenge, list_challenge_ids
        ids = list_challenge_ids()
    except Exception:
        # Missing/malformed catalog must not block the demo launch.
        return None
    if not ids:
        return None
    print()
    print("Challenge modes (enter number, or press Enter for default open start):")
    for i, cid in enumerate(ids, start=1):
        ch = get_challenge(cid)
        print(f"  [{i}] {ch.title:<22} {ch.description}")
    try:
        raw = input("Choice: ").strip()
    except EOFError:
        return None
    if not raw:
        return None
    try:
        idx = int(raw) - 1
    except ValueError:
        print(f"  (unrecognized choice '{raw}' — starting default open run)")
        return None
    if not 0 <= idx < len(ids):
        print(f"  (out of range — starting default open run)")
        return None
    return get_challenge(ids[idx])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="aetherweave",
        description="AetherWeave — Sovereign Life Simulator (local-first, emergent, hybrid rules + agents).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    # new
    p_new = subparsers.add_parser("new", help="Create a new life (generates seed if not provided).")
    p_new.add_argument("--seed", type=int, default=None, help="World seed for reproducibility.")
    p_new.add_argument(
        "--challenge",
        default=None,
        help=(
            "Apply a challenge mode by id (see data/challenges.yaml). "
            "Use 'list' to print available challenges and exit."
        ),
    )

    # play
    p_play = subparsers.add_parser("play", help="Launch TUI and play/resume a life.")
    p_play.add_argument("life_id", help="Life identifier (from `aetherweave list`).")

    # sim (harness)
    p_sim = subparsers.add_parser("sim", help="Run headless simulation(s) for testing/balance.")
    p_sim.add_argument("--years", type=int, default=80, help="Years per life.")
    p_sim.add_argument("--seed", type=int, default=42, help="Base seed.")
    p_sim.add_argument("--lives", type=int, default=3, help="Number of lives to simulate.")
    p_sim.add_argument(
        "--strategies",
        default=None,
        help=(
            "Comma-separated strategy names "
            "(family_first,career_climber,risk_taker,hedonist,balanced). "
            "When set, --lives becomes lives-per-strategy and the strategy harness runs."
        ),
    )

    # audit — internal balance auditor (Phase 4)
    p_audit = subparsers.add_parser(
        "audit",
        help=(
            "Run the 4x5 strategy sweep (20 lives) and write a balance "
            "report under reports/audit_<seed_base>.md."
        ),
    )
    p_audit.add_argument(
        "--seed-base",
        type=int,
        default=1729,
        help="Base seed for the cohort (default: 1729).",
    )
    p_audit.add_argument(
        "--lives-per",
        type=int,
        default=4,
        help="Lives per strategy (default: 4).",
    )
    p_audit.add_argument(
        "--years",
        type=int,
        default=90,
        help="Years per life (default: 90).",
    )
    p_audit.add_argument(
        "--report-dir",
        type=Path,
        default=Path("reports"),
        help="Directory for the audit report (default: reports/).",
    )

    # list
    subparsers.add_parser("list", help="List saved lives in the local data directory.")

    # god — launch the TUI directly into the god-view browser
    subparsers.add_parser(
        "god",
        help=(
            "Launch the TUI directly into god-view (browse every saved life; "
            "Enter opens a read-only postmortem)."
        ),
    )

    # continue — start a new life rooted at a child of the deceased protagonist
    p_cont = subparsers.add_parser(
        "continue",
        help=(
            "Continue as a living child of a deceased protagonist. "
            "Prior world (event_log, macro_events, characters, graph) is preserved."
        ),
    )
    p_cont.add_argument(
        "--from",
        dest="from_life",
        required=True,
        help="Source life id (must be a saved life whose protagonist has died).",
    )
    p_cont.add_argument(
        "--as",
        dest="as_child",
        required=False,
        default=None,
        help=(
            "Child id to continue as. If omitted, lists eligible children and exits."
        ),
    )

    # export — write operator-facing artifacts (currently: --memoir markdown)
    p_export = subparsers.add_parser(
        "export",
        help="Export an artifact from a saved life (memoir markdown, diary JSON).",
    )
    p_export.add_argument("life_id", help="Life identifier (from `aetherweave list`).")
    p_export.add_argument(
        "--memoir",
        action="store_true",
        help="Render a Markdown memoir for the life.",
    )
    p_export.add_argument(
        "--diary",
        action="store_true",
        help="Render a JSON diary timeline (events, memories, aspirations, ribbons).",
    )
    p_export.add_argument(
        "--viz",
        action="store_true",
        help=(
            "Render the three visual artifacts (life curves, event timeline, "
            "family tree) as PNGs. Requires the 'viz' extra (matplotlib)."
        ),
    )
    p_export.add_argument(
        "--out",
        type=Path,
        default=None,
        help=(
            "Output path (memoir or diary mode). Default: "
            "<data_dir>/exports/<life_id>_memoir.md or _diary.json."
        ),
    )
    p_export.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory (viz mode). Default: <data_dir>/exports/<life_id>_viz/",
    )

    # future: config, doctor, etc.

    args = parser.parse_args(argv)

    if args.command == "new":
        if args.challenge == "list":
            ids = list_challenge_ids()
            print("Available challenges:")
            for cid in ids:
                ch = get_challenge(cid)
                print(f"  {ch.id:<22} {ch.title}")
                print(f"    {ch.description}")
            return 0
        seed = args.seed or (hash(str(time.time())) % 999999)
        world = create_initial_world(seed)
        applied: str | None = None
        if args.challenge:
            try:
                challenge = get_challenge(args.challenge)
            except KeyError:
                print(
                    f"Unknown challenge '{args.challenge}'. "
                    f"Try: aetherweave new --challenge list"
                )
                return 2
            apply_challenge(world, challenge)
            applied = challenge.id
        try:
            path = save_world(world)
        except SaveError as e:
            print(f"FAILED to save new life: {e.cause} at {e.path}")
            return 1
        suffix = f" challenge={applied}" if applied else ""
        print(f"Created life id={path.stem} seed={seed} year={world.current_year}{suffix}")
        print(f"  Saved to {path}")
        print("Run: aetherweave play", path.stem)
        return 0

    if args.command == "play":
        # Lock the life FIRST so two concurrent `play <same id>` sessions
        # don't quietly clobber each other's autosaves. Stale locks left
        # by crashed processes are reclaimed automatically by acquire.
        try:
            world = load_world(args.life_id, acquire=True)
        except LifeLockedError as e:
            holder = e.holder
            print(
                f"Refusing to play '{args.life_id}': already locked by "
                f"pid={holder.get('pid')} on {holder.get('host')} "
                f"(since {holder.get('acquired_at')})."
            )
            print(
                "  If you're sure no other session is running, delete "
                f"<data_dir>/lives/{args.life_id}.lock and retry."
            )
            return 2
        except Exception:
            print(f"Could not load exact life '{args.life_id}', launching fresh demo TUI instead.")
            from aetherweave.ui import run_tui
            run_tui(seed=hash(args.life_id) % 100000)
            return 0

        print(f"Loaded {args.life_id} — launching TUI with live engine...")
        from aetherweave.ui import AetherWeaveApp
        # Re-hydrate a Director from the loaded world and pin the life_id
        # so autosaves update THIS life instead of minting a new sibling
        # each time.
        app = AetherWeaveApp(seed=world.seed, life_id=args.life_id)
        app.world = world
        _engine = __import__(
            "aetherweave.simulation.engine",
            fromlist=["default_director"],
        )
        app.director = _engine.default_director(world)
        try:
            app.run()
        finally:
            # Release whether the TUI exited cleanly or crashed — the
            # next `play <id>` invocation should be able to resume.
            release_lock(args.life_id)
            if app._last_save_error:
                print(app._last_save_error)
        return 0

    if args.command == "sim":
        if args.strategies:
            # Strategy harness path. --lives becomes lives per strategy so a
            # caller can dial cohort size without re-specifying the harness CLI.
            # ``scripts/`` lives at the repo root (outside ``src/``) so it stays
            # out of the published wheel. Resolve it from the installed package
            # path and prepend to sys.path on demand so this works whether the
            # CLI is invoked from the venv shim or via ``python -m``.
            import sys as _sys
            _repo_root = Path(__file__).resolve().parents[2]
            if (_repo_root / "scripts" / "sim_harness.py").exists():
                if str(_repo_root) not in _sys.path:
                    _sys.path.insert(0, str(_repo_root))
            from scripts.sim_harness import run_harness
            names = [s.strip() for s in args.strategies.split(",") if s.strip()]
            print(
                f"Strategy harness: {len(names)} strategies x {args.lives} lives x "
                f"{args.years} years, base seed {args.seed}"
            )
            summary = run_harness(
                strategies=names,
                lives_per=args.lives,
                years=args.years,
                base_seed=args.seed,
            )
            compact = {k: v for k, v in summary.items() if k == "_meta"}
            for k, v in summary.items():
                if k == "_meta":
                    continue
                compact[k] = v["aggregate"]
            print(json.dumps(compact, indent=2, sort_keys=True))
            return 0

        print(f"Running {args.lives} headless simulation(s): {args.years} years, base seed {args.seed}")
        print("(34-agent Director + pure rules — deterministic; template narrative unless an LLM is wired)")
        for i in range(args.lives):
            s = args.seed + i
            results = run_years(args.years, seed=s)
            final = results[-1]
            print(f"  life-{i} seed={s}: years={len(results)} final_year={final.year} "
                  f"vitality~{final.deltas.get('vitality', '?')} death={final.death_occurred}")
            if len(results) > 3:
                print(f"    sample: {results[3].narrative[:75]}...")
        print("Tip: use `aetherweave sim --strategies family_first,career_climber,risk_taker,hedonist,balanced` "
              "for the strategy harness, or `aetherweave audit` for the 5-strategy balance report.")
        return 0

    if args.command == "audit":
        # Same on-demand sys.path graft we use for `sim --strategies`: the
        # ``scripts/`` directory lives at the repo root (outside ``src/``) so
        # it's not on the installed wheel's import path by default.
        import sys as _sys
        _repo_root = Path(__file__).resolve().parents[2]
        if (_repo_root / "scripts" / "auditor.py").exists():
            if str(_repo_root) not in _sys.path:
                _sys.path.insert(0, str(_repo_root))
        from scripts.auditor import run_audit
        print(
            f"Auditor: 5 strategies x {args.lives_per} lives x {args.years} years, "
            f"seed_base {args.seed_base}"
        )
        result = run_audit(
            seed_base=args.seed_base,
            lives_per=args.lives_per,
            years=args.years,
            report_dir=args.report_dir,
        )
        print(f"Audit report written to {result['report_path']}")
        print(f"  rows: {len(result['rows'])}")
        print(f"  determinism: {'PASS' if result['determinism_passed'] else 'FAIL'}")
        print(f"  degenerate findings: {len(result['degenerate_findings'])}")
        print(f"  solved findings: {len(result['solved_findings'])}")
        print(f"  unobtainable ribbons: {len(result['unobtainable_ribbons'])}")
        return 0

    if args.command == "continue":
        try:
            world = load_world(args.from_life)
        except Exception as e:
            print(f"Could not load life '{args.from_life}': {e}")
            return 2
        prot = world.protagonist()
        if prot.death_year is None:
            print(
                f"Cannot continue: protagonist {prot.name} ({prot.id}) is still alive."
            )
            return 2
        eligible = living_children_of_protagonist(world)
        if not eligible:
            print(
                f"No living children of {prot.name} ({prot.id}) — lineage ends here."
            )
            return 2
        if args.as_child is None:
            print(f"Eligible children of {prot.name} ({prot.id}):")
            for child in eligible:
                age = world.current_year - child.birth_year
                print(f"  {child.id:<32} {child.name:<28} age {age}")
            print(
                "Re-run with --as <child_id> to continue as one of the above."
            )
            return 0
        try:
            continue_as_child(world, args.as_child)
        except ValueError as e:
            print(f"Cannot continue: {e}")
            return 2
        # Save the reseated world under a NEW life id so the prior run's
        # postmortem snapshot remains intact. ``save_world`` mints a fresh
        # id from seed + timestamp when life_id is None.
        try:
            path = save_world(world)
        except SaveError as e:
            print(f"FAILED to save continued life: {e.cause} at {e.path}")
            return 1
        new_prot = world.protagonist()
        print(
            f"Continuing as {new_prot.name} ({new_prot.id}) — "
            f"new life id={path.stem}, year={world.current_year}"
        )
        print(f"  Saved to {path}")
        print(f"Run: aetherweave play {path.stem}")
        return 0

    if args.command == "export":
        # Memoir, diary, and viz are the artifacts today; the subcommand
        # is shaped so additional formats can land without a CLI
        # re-design.
        if not args.memoir and not args.diary and not args.viz:
            print("Specify an artifact, e.g. --memoir, --diary, or --viz")
            return 2
        try:
            world = load_world(args.life_id)
        except Exception as e:
            print(f"Could not load life '{args.life_id}': {e}")
            return 2
        from aetherweave.persistence.store import get_data_dir

        if args.memoir:
            from aetherweave.exporters import export_memoir
            out_path = args.out
            if out_path is None:
                out_path = get_data_dir() / "exports" / f"{args.life_id}_memoir.md"
            written = export_memoir(world, out_path)
            print(f"Memoir written to {written}")

        if args.diary:
            from aetherweave.exporters import export_diary
            # --out is shared between memoir and diary; when both flags
            # are set we don't want diary to clobber the memoir path, so
            # fall back to the default whenever memoir already consumed
            # the explicit --out.
            diary_out = args.out if (args.out is not None and not args.memoir) else None
            if diary_out is None:
                diary_out = get_data_dir() / "exports" / f"{args.life_id}_diary.json"
            written = export_diary(world, diary_out)
            print(f"Diary written to {written}")

        if args.viz:
            # Lazy import so a missing matplotlib doesn't trip the
            # subcommand surface for the memoir-only path.
            from aetherweave.exporters import VIZ_INSTALL_HINT, export_viz_all
            out_dir = args.out_dir
            if out_dir is None:
                out_dir = get_data_dir() / "exports" / f"{args.life_id}_viz"
            try:
                written = export_viz_all(world, out_dir)
            except ImportError:
                # matplotlib unavailable — print install hint and exit
                # cleanly (0) so this is recoverable in a shell loop.
                print(VIZ_INSTALL_HINT)
                return 0
            for name, path in written.items():
                print(f"{name}: {path}")
        return 0

    if args.command == "list":
        lives = list_saved()
        if not lives:
            print("No lives yet. Try: aetherweave new --seed 42")
            return 0
        print("Saved lives:")
        for l in lives[-10:]:
            print(f"  {l['id']:<20} seed={l['seed']} year={l['current_year']}  {l.get('protagonist','')}")
        return 0

    if args.command == "god":
        # Lazy import so a missing display / Textual install only trips
        # this subcommand, not the rest of the CLI surface.
        try:
            from aetherweave.ui import run_godview
            run_godview()
        except Exception as e:
            print("Could not launch god-view TUI:", e)
            print("Fallback: aetherweave list")
            return 1
        return 0

    # default: no subcommand — launch the live TUI with the full 34-agent fleet
    print(f"AetherWeave {__version__}")
    chosen_challenge = _prompt_challenge_if_interactive()
    print("Launching TUI demo (real engine + pure rules, live stepping)...")
    try:
        seed = 1729
        if chosen_challenge is None:
            from aetherweave.ui import run_tui
            run_tui(seed=seed)
        else:
            # Pre-build the world so the challenge overrides land before the
            # Director sees the protagonist; AetherWeaveApp re-hydrates the
            # Director from the assigned world the same way `play` does.
            from aetherweave.simulation import default_director
            from aetherweave.ui import AetherWeaveApp
            world = create_initial_world(seed)
            apply_challenge(world, chosen_challenge)
            app = AetherWeaveApp(seed=seed)
            app.world = world
            app.director = default_director(world)
            print(f"  Challenge: {chosen_challenge.title}")
            app.run()
    except Exception as e:
        print("TUI launch issue (may need full textual deps or display):", e)
        print("You can still run headless: aetherweave sim --lives 3 --years 30")
    return 0


if __name__ == "__main__":
    sys.exit(main())