"""Visual exporter — matplotlib is an optional extra.

We pin two contracts:

  1. When matplotlib is *unavailable*, ``export_life_curves`` and
     ``export_event_timeline`` raise a clean ``ImportError`` carrying
     the install hint, and ``export_family_tree`` writes the ASCII
     fallback (so the function still produces a useful artifact).

  2. When matplotlib *is* installed, the three exporters each produce
     a non-empty file at the requested path. Skipped (not failed) when
     matplotlib isn't present so the test suite works against the
     bare-install path as well.

Strategy for (1): we don't physically uninstall matplotlib. Instead we
poison ``sys.modules['matplotlib']`` so the lazy import inside each
function fails the way it would on a bare install. The viz module
re-imports matplotlib on every call, so a per-test poison is enough.
"""
from __future__ import annotations

import builtins
import importlib
import sys
from pathlib import Path

import pytest

from aetherweave.exporters import viz as viz_module
from aetherweave.simulation import create_initial_world, default_director


@pytest.fixture
def small_world():
    """30-year run so the event log has enough variety to chart but
    test wall-clock stays well under a second.
    """
    world = create_initial_world(seed=7331)
    director = default_director(world)
    for _ in range(30):
        res = director.run_year()
        if res.death_occurred:
            break
    return world


def _force_matplotlib_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make any ``import matplotlib`` inside viz.py raise ImportError.

    We intercept ``builtins.__import__`` for the duration of the test;
    the lazy-import-inside-function pattern in viz.py means this is
    the cheapest faithful reproduction of a bare-install environment.
    """
    real_import = builtins.__import__

    def _shim(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "matplotlib" or name.startswith("matplotlib."):
            raise ImportError("No module named 'matplotlib'")
        return real_import(name, globals, locals, fromlist, level)

    # Drop any cached matplotlib so the import system is forced through
    # our shim rather than handing back the cached module object.
    for cached in list(sys.modules):
        if cached == "matplotlib" or cached.startswith("matplotlib."):
            monkeypatch.delitem(sys.modules, cached, raising=False)
    monkeypatch.setattr(builtins, "__import__", _shim)


# ---------------------------------------------------------------------------
# (1) matplotlib absent — clean ImportError + ASCII fallback
# ---------------------------------------------------------------------------


def test_life_curves_raises_clean_import_error_when_matplotlib_missing(
    small_world, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _force_matplotlib_missing(monkeypatch)
    out = tmp_path / "curves.png"
    with pytest.raises(ImportError) as excinfo:
        viz_module.export_life_curves(small_world, out)
    # Install hint must be carried through so the CLI can surface it
    # verbatim without having to special-case the message.
    assert "uv sync --extra viz" in str(excinfo.value)
    assert not out.exists()


def test_event_timeline_raises_clean_import_error_when_matplotlib_missing(
    small_world, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _force_matplotlib_missing(monkeypatch)
    out = tmp_path / "timeline.png"
    with pytest.raises(ImportError) as excinfo:
        viz_module.export_event_timeline(small_world, out)
    assert "uv sync --extra viz" in str(excinfo.value)
    assert not out.exists()


def test_family_tree_falls_back_to_ascii_when_matplotlib_missing(
    small_world, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _force_matplotlib_missing(monkeypatch)
    out = tmp_path / "tree.png"
    written = viz_module.export_family_tree(small_world, out)
    # ASCII fallback writes to .txt rather than honoring the .png
    # suffix so callers don't mistake the file for a binary image.
    assert written.suffix == ".txt"
    assert written.exists()
    body = written.read_text()
    prot_name = small_world.protagonist().name
    assert prot_name in body
    assert "Family tree" in body


# ---------------------------------------------------------------------------
# (2) matplotlib present — produces a real PNG. Skipped on bare install.
# ---------------------------------------------------------------------------


def _matplotlib_available() -> bool:
    try:
        importlib.import_module("matplotlib")
        return True
    except ImportError:
        return False


_REQUIRES_MPL = pytest.mark.skipif(
    not _matplotlib_available(),
    reason="matplotlib not installed (install with `uv sync --extra viz`)",
)


@_REQUIRES_MPL
def test_life_curves_produces_valid_png_when_matplotlib_present(
    small_world, tmp_path: Path
) -> None:
    out = tmp_path / "curves.png"
    written = viz_module.export_life_curves(small_world, out)
    assert written == out
    assert out.exists()
    # PNG magic bytes — cheapest "this is a real image" check that
    # doesn't require pulling in PIL.
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert out.stat().st_size > 1024


@_REQUIRES_MPL
def test_event_timeline_produces_valid_png_when_matplotlib_present(
    small_world, tmp_path: Path
) -> None:
    out = tmp_path / "timeline.png"
    written = viz_module.export_event_timeline(small_world, out)
    assert written == out
    assert out.exists()
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert out.stat().st_size > 1024


@_REQUIRES_MPL
def test_family_tree_produces_valid_png_when_matplotlib_present(
    small_world, tmp_path: Path
) -> None:
    out = tmp_path / "tree.png"
    written = viz_module.export_family_tree(small_world, out)
    assert written == out
    assert out.exists()
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert out.stat().st_size > 1024


# ---------------------------------------------------------------------------
# (3) export_all aggregator routes the unavailable path cleanly too.
# ---------------------------------------------------------------------------


def test_export_all_propagates_import_error_from_first_chart(
    small_world, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``export_all`` calls life_curves first; that ImportError must
    bubble up so the CLI can catch it and print the install hint."""
    _force_matplotlib_missing(monkeypatch)
    out_dir = tmp_path / "viz_out"
    with pytest.raises(ImportError):
        viz_module.export_all(small_world, out_dir)
