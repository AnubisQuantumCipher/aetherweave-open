"""Per-life concurrency control tests.

The cooperative ``.lock`` file is the single source of mutual exclusion
between the autoplay LaunchAgent and any number of MCP tool calls. The
non-blocking ``try_acquire_lock`` / ``try_lifelock`` helpers let the
auto-tick paths observe contention without raising, so a Grok call mid-
flight never blocks the next autoplay minute and vice versa. These tests
pin the invariants the racing surfaces depend on:

* a free life yields a holder dict
* a held life yields ``None`` (never an exception)
* the context manager always runs the with-block exactly once
* the context manager only releases when we actually acquired
* the autoplay entrypoint cooperatively skips a locked life
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from aetherweave import autoplay_entrypoint
from aetherweave.persistence import (
    LifeLockedError,
    acquire_lock,
    release_lock,
    save_world,
    try_acquire_lock,
    try_lifelock,
)
from aetherweave.simulation import create_initial_world


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Per-test scratch directory standing in for the real iCloud saves."""
    box = tmp_path / "AetherWeave"
    box.mkdir(parents=True, exist_ok=True)
    import aetherweave.persistence.store as store
    monkeypatch.setattr(store, "get_data_dir", lambda: box)
    yield box
    if box.exists():
        shutil.rmtree(box, ignore_errors=True)


def _mint_life(seed: int, life_id: str) -> None:
    world = create_initial_world(seed=seed)
    save_world(world, life_id=life_id)


def test_try_acquire_lock_returns_holder_on_free_life(sandbox: Path) -> None:
    _mint_life(seed=901, life_id="free")
    holder = try_acquire_lock("free")
    try:
        assert holder is not None
        assert isinstance(holder, dict)
        # The holder dict carries the identifying triple the release path
        # uses to refuse a stale-reclaim release.
        assert "pid" in holder
        assert "host" in holder
        assert "acquired_at" in holder
    finally:
        if holder is not None:
            release_lock("free", holder)


def test_try_acquire_lock_returns_none_on_contention(sandbox: Path) -> None:
    _mint_life(seed=902, life_id="held")
    first = acquire_lock("held")
    try:
        # Second non-blocking acquire must yield None, NOT raise — that's
        # the whole point of the helper. ``acquire_lock`` would have
        # raised ``LifeLockedError`` here.
        second = try_acquire_lock("held")
        assert second is None
    finally:
        release_lock("held", first)
    # After release, a third call succeeds again — proves the contention
    # was the lock state, not a permanent rejection.
    third = try_acquire_lock("held")
    try:
        assert third is not None
    finally:
        if third is not None:
            release_lock("held", third)


def test_try_lifelock_yields_none_on_contention(sandbox: Path) -> None:
    _mint_life(seed=903, life_id="contended")
    blocker = acquire_lock("contended")
    try:
        body_ran = False
        observed_holder: object = "<sentinel>"
        with try_lifelock("contended") as holder:
            body_ran = True
            observed_holder = holder
            # The body runs once regardless — caller is expected to check.
            # We MUST NOT have raised LifeLockedError here.
        assert body_ran, "with-block body must execute even on contention"
        assert observed_holder is None
    finally:
        release_lock("contended", blocker)


def test_try_lifelock_yields_holder_and_releases_on_exit(sandbox: Path) -> None:
    _mint_life(seed=904, life_id="happy")
    captured_holder: object = "<sentinel>"
    with try_lifelock("happy") as holder:
        captured_holder = holder
        assert holder is not None
        # Inside the with-block, a second non-blocking acquire must see
        # the lock held — proves try_lifelock actually took it.
        assert try_acquire_lock("happy") is None
    # After exit, the lock must be released — a fresh acquire succeeds.
    assert captured_holder is not None
    follow_up = try_acquire_lock("happy")
    try:
        assert follow_up is not None, "exit must release the lock"
    finally:
        if follow_up is not None:
            release_lock("happy", follow_up)


def test_try_lifelock_does_not_release_when_acquire_failed(sandbox: Path) -> None:
    """Defends the held lock from being released by a contended with-block.

    The original holder must still own the lock after the contended
    with-block exits — otherwise a racing autoplay tick would silently
    steal the lock from an active player session.
    """
    _mint_life(seed=905, life_id="defended")
    real_holder = acquire_lock("defended")
    try:
        with try_lifelock("defended") as holder:
            assert holder is None
        # The original holder must still be in place.
        contention_check = try_acquire_lock("defended")
        assert contention_check is None, (
            "contended try_lifelock must NOT have released the original holder"
        )
    finally:
        release_lock("defended", real_holder)


def test_autoplay_main_skips_locked_life_without_crashing(
    sandbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A held life under autoplay tick must skip cleanly, not crash.

    Simulates a Grok MCP call holding the lock while the per-minute
    LaunchAgent fires: the autoplay loop must observe contention, log
    it on stderr, exit 0 (so launchd doesn't throttle), and leave the
    life's saved state intact.
    """
    _mint_life(seed=906, life_id="locked_during_tick")
    holder = acquire_lock("locked_during_tick")
    try:
        rc = autoplay_entrypoint.main()
        assert rc == 0
        captured = capsys.readouterr()
        # The contention note must mention the life id and the word
        # "locked" so an operator scanning stderr can spot it.
        assert "locked_during_tick" in captured.err
        assert "locked" in captured.err.lower()
    finally:
        release_lock("locked_during_tick", holder)


def test_try_lifelock_raises_other_errors_through(sandbox: Path) -> None:
    """Only LifeLockedError is swallowed; unrelated errors must propagate.

    Guarding against a future refactor that catches ``Exception`` too
    broadly and silently turns a corrupt-lock or permission error into
    a phantom None return.
    """
    import aetherweave.persistence.store as store

    def _boom(_life_id: str) -> dict:
        raise PermissionError("synthetic permission error from acquire_lock")

    # Patch the underlying acquire_lock so try_acquire_lock sees a
    # non-LifeLockedError exception. The helper must NOT swallow it.
    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(store, "acquire_lock", _boom)
        with pytest.raises(PermissionError):
            try_acquire_lock("anything")
    finally:
        monkey.undo()


def test_try_lifelock_release_only_fires_on_acquire(sandbox: Path) -> None:
    """release_lock must NOT be called when try_acquire_lock returned None.

    Pinning the release-only-on-acquire invariant explicitly so a future
    refactor can't accidentally call release on a None holder and trip
    a TypeError or, worse, release someone else's lock.
    """
    import aetherweave.persistence.store as store

    _mint_life(seed=907, life_id="no_double_release")
    blocker = acquire_lock("no_double_release")

    release_calls: list[tuple] = []
    real_release = store.release_lock

    def _spy_release(life_id, holder=None):
        release_calls.append((life_id, holder))
        return real_release(life_id, holder)

    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(store, "release_lock", _spy_release)
        with try_lifelock("no_double_release") as holder:
            assert holder is None
        # No release should have fired from the contended with-block.
        assert release_calls == [], (
            "release_lock must not be called when the try-acquire returned None"
        )
    finally:
        monkey.undo()
        real_release("no_double_release", blocker)
