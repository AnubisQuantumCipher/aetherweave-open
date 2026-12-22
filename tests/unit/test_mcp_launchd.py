"""Tests for the macOS LaunchAgent helper for the MCP server."""
from __future__ import annotations

import plistlib
import stat
from pathlib import Path

from aetherweave import mcp_launchd


def test_build_plist_keeps_local_http_server_alive() -> None:
    plist = mcp_launchd.build_plist(
        command="/tmp/venv/bin/aetherweave-mcp",
        token_file=Path("/tmp/aether-token"),
        transport="streamable-http",
        host="127.0.0.1",
        port=9123,
        public_url="https://example.ngrok-free.dev",
        allowed_hosts=["example.ngrok-free.dev"],
        allowed_origins=["https://example.ngrok-free.dev"],
        label="com.example.aetherweave.mcp",
        log_dir=Path("/tmp/logs"),
    )

    assert plist["Label"] == "com.example.aetherweave.mcp"
    assert plist["RunAtLoad"] is True
    assert plist["KeepAlive"] is True
    assert plist["ProgramArguments"] == [
        "/tmp/venv/bin/aetherweave-mcp",
        "--transport", "streamable-http",
        "--host", "127.0.0.1",
        "--port", "9123",
        "--token-file", "/tmp/aether-token",
        "--public-url", "https://example.ngrok-free.dev",
        "--allowed-host", "example.ngrok-free.dev",
        "--allowed-origin", "https://example.ngrok-free.dev",
    ]
    assert plist["EnvironmentVariables"]["AETHERWEAVE_MCP_TOKEN_FILE"] == "/tmp/aether-token"
    assert plist["StandardOutPath"] == "/tmp/logs/aetherweave-mcp.out.log"
    assert plist["StandardErrorPath"] == "/tmp/logs/aetherweave-mcp.err.log"


def test_install_writes_secure_token_file_and_plist(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(mcp_launchd.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(mcp_launchd.shutil, "which", lambda name: f"/tmp/bin/{name}")

    rc = mcp_launchd.main([
        "install",
        "--no-load",
        "--label", "com.example.aetherweave.mcp",
        "--transport", "streamable-http",
        "--host", "127.0.0.1",
        "--port", "9123",
        "--public-url", "https://example.ngrok-free.dev",
        "--allowed-host", "example.ngrok-free.dev",
        "--token", "secret-token",
    ])

    assert rc == 0
    token_file = tmp_path / "Library/Application Support/AetherWeave/mcp_token"
    assert token_file.read_text() == "secret-token\n"
    assert stat.S_IMODE(token_file.stat().st_mode) == 0o600

    plist_path = tmp_path / "Library/LaunchAgents/com.example.aetherweave.mcp.plist"
    plist = plistlib.loads(plist_path.read_bytes())
    assert plist["ProgramArguments"][0] == "/tmp/bin/aetherweave-mcp"
    assert "--token-file" in plist["ProgramArguments"]
    assert str(token_file) in plist["ProgramArguments"]
    assert "https://example.ngrok-free.dev" in plist["ProgramArguments"]
    assert "example.ngrok-free.dev" in plist["ProgramArguments"]
