"""Smoke tests for the aetherweave-web entrypoint module."""

from __future__ import annotations

import aetherweave.web_entrypoint as web_entrypoint


def test_module_imports() -> None:
    assert web_entrypoint is not None


def test_main_is_callable() -> None:
    assert callable(web_entrypoint.main)


def test_app_target_points_at_textual_app() -> None:
    assert web_entrypoint.APP_TARGET == "aetherweave.ui.app:AetherWeaveApp"


def test_main_fails_closed_when_textual_serve_missing(monkeypatch, capsys) -> None:
    """When textual-serve isn't installed and the textual CLI isn't on PATH,
    main() must print the install hint to stderr and exit 2 — NOT launch a
    missing binary (the original bug). Monkeypatch every attempt to return
    None so we exercise the fail-closed branch deterministically.
    """
    monkeypatch.setattr(web_entrypoint, "_try_textual_serve_module", lambda: None)
    monkeypatch.setattr(web_entrypoint, "_try_textual_dot_serve", lambda: None)
    monkeypatch.setattr(web_entrypoint, "_try_console_command", lambda: None)

    rc = web_entrypoint.main()
    err = capsys.readouterr().err

    assert rc == 2
    assert "textual-serve" in err
    assert "pip install" in err
