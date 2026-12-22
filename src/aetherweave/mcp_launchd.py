"""macOS LaunchAgent installer for the AetherWeave MCP server."""
from __future__ import annotations

import argparse
import os
import plistlib
import secrets
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_LABEL = "com.aetherweave.mcp"
DEFAULT_TRANSPORT = "streamable-http"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def _support_dir() -> Path:
    return Path.home() / "Library" / "Application Support" / "AetherWeave"


def _launch_agents_dir() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def _log_dir() -> Path:
    return Path.home() / "Library" / "Logs" / "AetherWeave"


def build_plist(
    *,
    command: str,
    token_file: Path,
    transport: str,
    host: str,
    port: int,
    public_url: str | None = None,
    allowed_hosts: list[str] | None = None,
    allowed_origins: list[str] | None = None,
    label: str = DEFAULT_LABEL,
    log_dir: Path | None = None,
) -> dict[str, Any]:
    """Return a LaunchAgent plist that restarts the MCP HTTP server."""
    logs = log_dir or _log_dir()
    token_file = token_file.expanduser()
    program_arguments = [
        command,
        "--transport", transport,
        "--host", host,
        "--port", str(port),
        "--token-file", str(token_file),
    ]
    if public_url:
        program_arguments.extend(["--public-url", public_url])
    for allowed_host in allowed_hosts or []:
        program_arguments.extend(["--allowed-host", allowed_host])
    for allowed_origin in allowed_origins or []:
        program_arguments.extend(["--allowed-origin", allowed_origin])
    return {
        "Label": label,
        "ProgramArguments": program_arguments,
        "EnvironmentVariables": {
            "AETHERWEAVE_MCP_TOKEN_FILE": str(token_file),
        },
        "RunAtLoad": True,
        "KeepAlive": True,
        "ProcessType": "Background",
        "ThrottleInterval": 10,
        "StandardOutPath": str(logs / "aetherweave-mcp.out.log"),
        "StandardErrorPath": str(logs / "aetherweave-mcp.err.log"),
    }


def _write_token_file(token_file: Path, token: str | None) -> str:
    token_file = token_file.expanduser()
    token_file.parent.mkdir(parents=True, exist_ok=True)
    existing = token_file.read_text().strip() if token_file.exists() else ""
    value = token or existing or secrets.token_hex(32)
    token_file.write_text(f"{value}\n")
    token_file.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return value


def _resolve_command(command: str | None) -> str:
    if command:
        return command
    resolved = shutil.which("aetherweave-mcp")
    if not resolved:
        raise RuntimeError("could not find aetherweave-mcp on PATH; pass --command explicitly")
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
    token_file = Path(args.token_file).expanduser() if args.token_file else _support_dir() / "mcp_token"
    _write_token_file(token_file, args.token)

    launch_dir = _launch_agents_dir()
    launch_dir.mkdir(parents=True, exist_ok=True)
    logs = _log_dir()
    logs.mkdir(parents=True, exist_ok=True)
    plist_path = launch_dir / f"{args.label}.plist"
    plist = build_plist(
        command=command,
        token_file=token_file,
        transport=args.transport,
        host=args.host,
        port=args.port,
        public_url=args.public_url,
        allowed_hosts=args.allowed_host,
        allowed_origins=args.allowed_origin,
        label=args.label,
        log_dir=logs,
    )
    plist_path.write_bytes(plistlib.dumps(plist, sort_keys=False))

    if not args.no_load:
        _run_launchctl("bootout", _bootstrap_target(), str(plist_path), check=False)
        _run_launchctl("bootstrap", _bootstrap_target(), str(plist_path))
        _run_launchctl("kickstart", "-k", _domain_target(args.label), check=False)

    print(f"Installed {args.label} at {plist_path}")
    print(f"Token file: {token_file}")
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
        prog="aetherweave-mcp-launchd",
        description="Install or inspect the macOS LaunchAgent for aetherweave-mcp.",
    )
    sub = parser.add_subparsers(dest="command_name", required=True)

    install = sub.add_parser("install", help="Write and load the LaunchAgent.")
    install.add_argument("--label", default=DEFAULT_LABEL)
    install.add_argument("--transport", choices=["sse", "streamable-http"], default=DEFAULT_TRANSPORT)
    install.add_argument("--host", default=DEFAULT_HOST)
    install.add_argument("--port", type=int, default=DEFAULT_PORT)
    install.add_argument("--public-url", help="Public HTTPS base URL, such as an ngrok domain.")
    install.add_argument("--token", help="Bearer token to write. Reuses or generates one if omitted.")
    install.add_argument("--token-file", help="Path to the 0600 token file.")
    install.add_argument("--command", help="Path to aetherweave-mcp. Defaults to PATH lookup.")
    install.add_argument(
        "--allowed-host",
        action="append",
        default=[],
        help="Trusted public Host header, such as an ngrok domain; repeatable.",
    )
    install.add_argument(
        "--allowed-origin",
        action="append",
        default=[],
        help="Trusted public Origin, such as https://example.ngrok-free.dev; repeatable.",
    )
    install.add_argument("--no-load", action="store_true", help="Write files but do not call launchctl.")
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
