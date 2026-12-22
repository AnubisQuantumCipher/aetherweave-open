"""Tests for the macOS LaunchAgent helper for the MCP server."""
from __future__ import annotations

import plistlib
import stat
from pathlib import Path

from aetherweave import mcp_launchd


def test_build_plist_refuses_legacy_remote_installation():
    import pytest
    with pytest.raises(RuntimeError, match="retired"):
        mcp_launchd.build_plist(command="synthetic", transport="streamable-http")


def test_install_refuses_remote_job_and_does_not_write_token(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(mcp_launchd.Path, "home", lambda: tmp_path)
    rc = mcp_launchd.main(["install", "--no-load", "--token", "synthetic"])
    assert rc == 2
    assert not list(tmp_path.iterdir())
