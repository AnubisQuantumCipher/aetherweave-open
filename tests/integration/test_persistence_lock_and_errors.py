"""Regression pins for the Persistence & Lock Safety group (issues 2/5/6).

These tests structurally encode three operator-visible invariants so
they can't silently regress:

* Issue 2 — Resume-by-ID must update the loaded life in place, not
  create a sibling. The manifest must end with exactly one entry per
  life across a load/step/save cycle.
* Issue 5 — Two concurrent ``play <id>`` sessions must be mutually
  exclusive. A stale lock left by a dead PID must be reclaimable; a
  cross-host lock must NOT be stolen.
* Issue 6 — A chmod-000 lives directory must raise ``SaveError`` with
  the underlying cause attached, not be silently swallowed. The TUI's
  ``_safe_autosave`` must surface the failure to its log and to
  ``_last_save_error``.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from aetherweave.persistence import (
    LifeLock,
    LifeLockedError,
    SaveError,
    acquire_lock,
    load_world,
    release_lock,
    save_world,
)
from aetherweave.persistence import list_lives as list_saved
from aetherweave.simulation import create_initial_world
from aetherweave.ui.app import AetherWeaveApp


@pytest.fixture()
def isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(
        "aetherweave.persistence.store.get_data_dir", lambda: tmp_path
    )
    return tmp_path


# ---------------------------------------------------------------------------
# Issue 2 — resume-by-ID updates same life
# ---------------------------------------------------------------------------


def test_resume_by_id_updates_same_life_not_a_sibling(
    isolated_data_dir: Path,
) -> None:
    world = create_initial_world(seed=42)
    path1 = save_world(world, life_id="resume_pin")
    assert path1.stem == "resume_pin"

    loaded = load_world("resume_pin")
    loaded.current_year += 1
    path2 = save_world(loaded, life_id="resume_pin")
    assert path2.stem == "resume_pin"

    ids = [life["id"] for life in list_saved()]
    assert ids.count("resume_pin") == 1, f"manifest should not duplicate: {ids}"
    assert load_world("resume_pin").current_year == loaded.current_year


def test_tui_pins_life_id_after_first_autosave(isolated_data_dir: Path) -> None:
    app = AetherWeaveApp(seed=99, life_id=None)
    assert app.life_id is None
    app._safe_autosave(context="first")
    first_id = app.life_id
    assert first_id is not None and first_id.startswith("life_99_")

    # Second autosave must reuse the freshly minted id, not mint another.
    app._safe_autosave(context="second")
    assert app.life_id == first_id

    ids = [life["id"] for life in list_saved()]
    assert ids.count(first_id) == 1, f"sibling minted on second save: {ids}"


# ---------------------------------------------------------------------------
# Issue 5 — concurrent play is mutually exclusive
# ---------------------------------------------------------------------------


def test_load_with_acquire_blocks_second_loader(isolated_data_dir: Path) -> None:
    save_world(create_initial_world(seed=11), life_id="conflict_pin")
    load_world("conflict_pin", acquire=True)
    try:
        with pytest.raises(LifeLockedError) as exc:
            load_world("conflict_pin", acquire=True)
        assert exc.value.life_id == "conflict_pin"
        assert exc.value.holder.get("pid") == os.getpid()
    finally:
        release_lock("conflict_pin")


def test_lifelock_context_manager_releases_on_exit(isolated_data_dir: Path) -> None:
    save_world(create_initial_world(seed=12), life_id="cm_pin")
    with LifeLock("cm_pin"):
        with pytest.raises(LifeLockedError):
            acquire_lock("cm_pin")
    # After CM exit the lock is gone — reacquire succeeds.
    holder = acquire_lock("cm_pin")
    release_lock("cm_pin", holder)


def test_stale_lock_from_dead_pid_is_reclaimable(isolated_data_dir: Path) -> None:
    save_world(create_initial_world(seed=13), life_id="stale_pin")
    lock_path = isolated_data_dir / "lives" / "stale_pin.lock"
    # Spawn a child and let it exit so we hold a PID that is guaranteed
    # dead and reaped. Hardcoding a low PID (the old approach used 2) is
    # not portable: in containers and as root, PID 2 is a live process.
    proc = subprocess.run(
        [sys.executable, "-c", "import os; print(os.getpid())"],
        capture_output=True,
        text=True,
        check=True,
    )
    dead_pid = int(proc.stdout.strip())
    stale = {"pid": dead_pid, "host": socket.gethostname(), "acquired_at": 0}
    lock_path.write_text(json.dumps(stale))

    holder = acquire_lock("stale_pin")
    try:
        # Re-read: we own it now.
        assert json.loads(lock_path.read_text())["pid"] == os.getpid()
    finally:
        release_lock("stale_pin", holder)


def test_cross_host_lock_is_not_stolen(isolated_data_dir: Path) -> None:
    save_world(create_initial_world(seed=14), life_id="xhost_pin")
    lock_path = isolated_data_dir / "lives" / "xhost_pin.lock"
    other = {"pid": 1, "host": "elsewhere.example.com", "acquired_at": 0}
    lock_path.write_text(json.dumps(other))
    with pytest.raises(LifeLockedError):
        acquire_lock("xhost_pin")


# ---------------------------------------------------------------------------
# Issue 6 — disk failure surfaces, never silent
# ---------------------------------------------------------------------------

# chmod-000 cannot block root (root bypasses permission bits), so the two
# unwritable-dir tests are meaningless under euid 0 — containers and CI
# images that run as root would see save_world succeed and fail the assert.
_not_root = pytest.mark.skipif(
    getattr(os, "geteuid", lambda: -1)() == 0,
    reason="permission-bit tests cannot fail as root",
)


@_not_root
def test_save_world_raises_save_error_when_lives_dir_unwritable(
    isolated_data_dir: Path,
) -> None:
    world = create_initial_world(seed=7)
    save_world(world, life_id="disk_pin")  # initial save to create lives/

    lives_dir = isolated_data_dir / "lives"
    original_mode = lives_dir.stat().st_mode
    os.chmod(lives_dir, 0o000)
    try:
        with pytest.raises(SaveError) as exc:
            save_world(world, life_id="disk_pin")
        assert exc.value.life_id == "disk_pin"
        assert isinstance(exc.value.cause, (PermissionError, OSError))
    finally:
        os.chmod(lives_dir, original_mode)


@_not_root
def test_tui_autosave_surfaces_failure_to_log_and_last_save_error(
    isolated_data_dir: Path,
) -> None:
    app = AetherWeaveApp(seed=8, life_id="tui_disk_pin")
    # Pre-create lives/ via a happy save so we can chmod it next.
    app._safe_autosave(context="prime")
    assert app._last_save_error is None

    lives_dir = isolated_data_dir / "lives"
    original_mode = lives_dir.stat().st_mode
    os.chmod(lives_dir, 0o000)
    try:
        app._safe_autosave(context="quit")
        assert app._last_save_error is not None
        assert "FAILED" in app._last_save_error
        assert "Progress NOT persisted" in app._last_save_error
    finally:
        os.chmod(lives_dir, original_mode)

    # Recovery: a subsequent autosave clears the error flag.
    app._safe_autosave(context="retry")
    assert app._last_save_error is None
