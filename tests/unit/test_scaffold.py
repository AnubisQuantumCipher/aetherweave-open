"""Phase 0/1 scaffolding smoke tests."""
from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from aetherweave import __version__
from aetherweave.cli import main


def test_version():
    project_file = Path(__file__).resolve().parents[2] / "pyproject.toml"
    with project_file.open("rb") as source:
        project_version = tomllib.load(source)["project"]["version"]
    assert __version__ == project_version


def test_cli_help(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "AetherWeave" in out
    assert "sim" in out


def test_cli_sim_stub(capsys):
    rc = main(["sim", "--lives", "2", "--years", "10", "--seed", "42"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "2 headless sim" in out or "Running 2" in out
    assert "seed 42" in out
