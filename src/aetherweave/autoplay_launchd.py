"""macOS LaunchAgent installer for the per-minute autoplay ticker.

Mirrors the ``mcp_launchd`` install/status/uninstall flow but installs
a second plist (``com.aetherweave.autoplay``) that runs the
``aetherweave-autoplay`` binary every 60 seconds via ``StartInterval``.
The autoplay job is short-lived — it exits as soon as it has walked
the manifest — so ``KeepAlive`` would burn battery. ``StartInterval``
gives us the "tick while the Mac is awake, sleep through suspend"
behavior we want.
"""
from __future__ import annotations

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_LABEL = "com.aetherweave.autoplay"
DEFAULT_INTERVAL_SECONDS = 60


def _launch_agents_dir() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def _log_dir() -> Path:
    return Path.home() / "Library" / "Logs" / "AetherWeave"


def build_plist(
    *,
    command: str,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
    label: str = DEFAULT_LABEL,
    log_dir: Path | None = None,
) -> dict[str, Any]:
    """Return a LaunchAgent plist that re-invokes the autoplay ticker.

    ``StartInterval`` is what makes this a "tick" daemon rather than a
    long-running one — launchd respawns the binary every
    ``interval_seconds`` while the host is awake.
    """
    logs = log_dir or _log_dir()
    return {
        "Label": label,
        "ProgramArguments": [command],
        "RunAtLoad": True,
        "StartInterval": int(interval_seconds),
        "ProcessType": "Background",
        "ThrottleInterval": 10,
        "StandardOutPath": str(logs / "autoplay.out.log"),
        "StandardErrorPath": str(logs / "autoplay.err.log"),
    }


def _resolve_command(command: str | None) -> str:
    if command:
        return command
    resolved = shutil.which("aetherweave-autoplay")
    if not resolved:
        raise RuntimeError(
            "could not find aetherweave-autoplay on PATH; pass --command explicitly"
        )
    return resolved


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
    command = _resolve_command(args.command)
    launch_dir = _launch_agents_dir()
    launch_dir.mkdir(parents=True, exist_ok=True)
    logs = _log_dir()
    logs.mkdir(parents=True, exist_ok=True)
    plist_path = launch_dir / f"{args.label}.plist"
    plist = build_plist(
        command=command,
        interval_seconds=args.interval,
        label=args.label,
        log_dir=logs,
    )
    plist_path.write_bytes(plistlib.dumps(plist, sort_keys=False))

    if not args.no_load:
        _run_launchctl("bootout", _bootstrap_target(), str(plist_path), check=False)
        _run_launchctl("bootstrap", _bootstrap_target(), str(plist_path))
        _run_launchctl("kickstart", "-k", _domain_target(args.label), check=False)

    print(f"Installed {args.label} at {plist_path}")
    print(f"Ticks every {args.interval}s while the Mac is awake")
    return 0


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
        description="Install or inspect the macOS LaunchAgent for aetherweave-autoplay.",
    )
    sub = parser.add_subparsers(dest="command_name", required=True)

    install = sub.add_parser("install", help="Write and load the LaunchAgent.")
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
