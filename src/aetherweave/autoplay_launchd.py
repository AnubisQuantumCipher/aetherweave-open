"""Legacy autoplay launchd recovery commands. New installations are retired."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_LABEL = "com.aetherweave.autoplay"
DEFAULT_INTERVAL_SECONDS = 60


def _launch_agents_dir() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def build_plist(*args, **kwargs):
    raise RuntimeError("Legacy LaunchAgent installation is retired.")


def _domain_target(label: str) -> str:
    return f"gui/{os.getuid()}/{label}"


def _bootstrap_target() -> str:
    return f"gui/{os.getuid()}"


def _run_launchctl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["launchctl", *args],
        check=check,
        text=True,
        capture_output=True,
    )


def _install(args: argparse.Namespace) -> int:
    print('Background autoplay is retired. Only explicit player-selected plans advance time.', file=sys.stderr)
    return 2


def _uninstall(args: argparse.Namespace) -> int:
    plist_path = _launch_agents_dir() / f"{args.label}.plist"
    _run_launchctl("bootout", _bootstrap_target(), str(plist_path), check=False)
    if plist_path.exists():
        plist_path.unlink()
    print(f"Uninstalled {args.label}")
    return 0


def _status(args: argparse.Namespace) -> int:
    proc = _run_launchctl("print", _domain_target(args.label), check=False)
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.stderr:
        print(proc.stderr, end="", file=sys.stderr)
    return proc.returncode


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aetherweave-autoplay-launchd",
        description="Inspect or uninstall the retired autoplay LaunchAgent.",
    )
    sub = parser.add_subparsers(dest="command_name", required=True)

    install = sub.add_parser("install", help="Retired; refuses to create a new LaunchAgent.")
    install.add_argument("--label", default=DEFAULT_LABEL)
    install.add_argument(
        "--interval",
        type=int,
        default=DEFAULT_INTERVAL_SECONDS,
        help="Seconds between ticks (default 60).",
    )
    install.add_argument(
        "--command", help="Path to aetherweave-autoplay. Defaults to PATH lookup."
    )
    install.add_argument(
        "--no-load",
        action="store_true",
        help="Write files but do not call launchctl.",
    )
    install.set_defaults(func=_install)

    uninstall = sub.add_parser("uninstall", help="Unload and remove the LaunchAgent plist.")
    uninstall.add_argument("--label", default=DEFAULT_LABEL)
    uninstall.set_defaults(func=_uninstall)

    status = sub.add_parser("status", help="Print launchctl status for the LaunchAgent.")
    status.add_argument("--label", default=DEFAULT_LABEL)
    status.set_defaults(func=_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        return args.func(args)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
