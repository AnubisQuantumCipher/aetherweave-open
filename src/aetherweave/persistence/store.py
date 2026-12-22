"""Phase 1 minimal persistence (atomic-ish JSON manifests + per-life state).

Later: full SQLite index, atomic temp+rename, hierarchical memory, schema migrations.

Lock semantics
--------------
A per-life ``<life_id>.lock`` file lives next to the life JSON. The lock
encodes ``{"pid": ..., "host": ..., "acquired_at": ...}`` so a stale
lock left over from a crashed process can be detected (PID no longer
alive on the same host) and silently reclaimed by the next caller.
Locks are cooperative — direct ``save_world`` callers still write — but
``load_world(..., acquire=True)`` and the ``LifeLock`` context manager
let the ``play`` surfaces refuse a second concurrent session.
"""
from __future__ import annotations

import contextlib
import json
import os
import socket
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Optional

import platformdirs

from aetherweave.models import WorldState


class LifeLockedError(RuntimeError):
    """Raised when a life is already locked by another live process."""

    def __init__(self, life_id: str, holder: dict[str, Any]) -> None:
        self.life_id = life_id
        self.holder = holder
        super().__init__(
            f"life '{life_id}' is locked by pid={holder.get('pid')} "
            f"host={holder.get('host')} since {holder.get('acquired_at')}"
        )


class SaveError(RuntimeError):
    """Raised when a world snapshot cannot be persisted.

    Wraps the underlying ``PermissionError`` / ``OSError`` and pins both
    the intended life id and the path so the UI can surface a precise
    "save failed at X because Y" line instead of swallowing the failure.
    """

    def __init__(self, life_id: str, path: Path, cause: BaseException) -> None:
        self.life_id = life_id
        self.path = path
        self.cause = cause
        super().__init__(f"save failed for life '{life_id}' at {path}: {cause}")


def get_data_dir() -> Path:
    """User-controlled sovereign data location."""
    base = platformdirs.user_data_dir("AetherWeave", "sicarii")
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _lives_dir() -> Path:
    d = get_data_dir() / "lives"
    d.mkdir(exist_ok=True)
    return d


def _lock_path(life_id: str) -> Path:
    return _lives_dir() / f"{life_id}.lock"


def _read_lock(path: Path) -> dict[str, Any] | None:
    try:
        raw = path.read_text()
    except (FileNotFoundError, PermissionError, OSError):
        return None
    try:
        data = json.loads(raw)
    except Exception:
        # Corrupt/empty lock file — treat as no holder so we can reclaim it.
        return None
    if not isinstance(data, dict):
        return None
    return data


def _holder_is_alive(holder: dict[str, Any]) -> bool:
    """Return True iff the holder pid is still a live process on this host.

    Cross-host locks are treated as alive (we cannot see the other host's
    process table) — this is the safer default and matches how editor
    lock files behave on shared volumes.
    """
    pid = holder.get("pid")
    host = holder.get("host")
    if not isinstance(pid, int) or pid <= 0:
        return False
    if host and host != socket.gethostname():
        # Different host — be conservative; do not steal.
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Process exists, we just can't signal it (different user).
        return True
    except OSError:
        return False
    return True


def acquire_lock(life_id: str) -> dict[str, Any]:
    """Atomically claim the lock for ``life_id``.

    Raises ``LifeLockedError`` when a live holder already owns the lock.
    A stale lock (PID not alive on this host) is silently reclaimed.

    Returns the holder dict that was written so the caller can later
    pass it (unmodified) to ``release_lock`` and refuse to release a
    lock that was rotated out from under it.
    """
    path = _lock_path(life_id)
    holder = {
        "pid": os.getpid(),
        "host": socket.gethostname(),
        "acquired_at": int(time.time()),
    }
    payload = json.dumps(holder).encode("utf-8")
    # Fast path: O_EXCL create. If that wins, we own the lock.
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        existing = _read_lock(path)
        if existing is not None and _holder_is_alive(existing):
            raise LifeLockedError(life_id, existing) from None
        # Stale or unreadable — reclaim by overwriting in place. We avoid
        # ``unlink`` so concurrent racers don't both succeed.
        try:
            with open(path, "wb") as fh:
                fh.write(payload)
        except (PermissionError, OSError) as e:
            # If we can't write the lock, treat the existing holder as
            # authoritative rather than silently proceeding unlocked.
            raise LifeLockedError(life_id, existing or {"pid": -1, "host": "?"}) from e
        return holder
    else:
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
        except (PermissionError, OSError) as e:
            # Roll back the empty lock we just created so the next caller
            # isn't stuck behind an unreadable holder we created.
            try:
                path.unlink()
            except OSError:
                pass
            raise LifeLockedError(life_id, {"pid": -1, "host": "?"}) from e
        return holder


def release_lock(life_id: str, holder: dict[str, Any] | None = None) -> bool:
    """Release the lock for ``life_id``.

    If ``holder`` is provided, the lock is only released when it still
    matches that holder (defends against a stale-reclaim race where
    process B took the lock from a crashed A and A briefly comes back).
    Returns True iff a lock file was removed.
    """
    path = _lock_path(life_id)
    if holder is not None:
        current = _read_lock(path)
        if current is None:
            return False
        if current.get("pid") != holder.get("pid") or current.get(
            "host"
        ) != holder.get("host"):
            # Not ours anymore; leave it for the real owner.
            return False
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        return False
    return True


class LifeLock:
    """Context manager wrapper around ``acquire_lock`` / ``release_lock``.

    Usage::

        with LifeLock(life_id):
            world = load_world(life_id)
            ...  # play
    """

    def __init__(self, life_id: str) -> None:
        self.life_id = life_id
        self.holder: dict[str, Any] | None = None

    def __enter__(self) -> LifeLock:
        self.holder = acquire_lock(self.life_id)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.holder is not None:
            release_lock(self.life_id, self.holder)
            self.holder = None


def try_acquire_lock(life_id: str) -> Optional[dict]:
    """Non-blocking lock acquire. Returns the holder dict on success, None on contention.

    Use inside MCP middleware + the autoplay LaunchAgent so contention is
    observable but never blocks. The cooperative ``acquire_lock`` raises
    ``LifeLockedError`` when a live holder owns the lock — that's the right
    behavior for an interactive ``play`` session that wants to refuse a
    second login, but the wrong behavior for the auto-tick path that just
    wants to skip this tick and try again later. This wrapper trades the
    exception for a None return.
    """
    try:
        return acquire_lock(life_id)
    except LifeLockedError:
        return None


@contextlib.contextmanager
def try_lifelock(life_id: str) -> Iterator[Optional[dict]]:
    """Context manager flavor of ``try_acquire_lock``.

    Yields the holder dict on success, None on contention. The caller must
    check ``holder is not None`` before mutating — the with-block body
    always runs exactly once either way, mirroring the standard
    ``contextlib`` convention. Releases on exit only when we actually
    acquired (None on entry means no release on exit).
    """
    holder = try_acquire_lock(life_id)
    try:
        yield holder
    finally:
        if holder is not None:
            release_lock(life_id, holder)


def save_world(world: WorldState, life_id: str | None = None) -> Path:
    """Write a life snapshot. Returns the path.

    Raises ``SaveError`` when the snapshot cannot be written (permission
    denied, disk full, manifest unwritable, etc.). Callers that
    previously swallowed errors must now decide explicitly whether to
    surface, retry, or log — the silent-loss path is gone.
    """
    d = _lives_dir()
    lid = life_id or f"life_{world.seed}_{int(time.time())}"
    path = d / f"{lid}.json"
    # atomic-ish: write temp then rename
    tmp = path.with_suffix(".tmp")
    try:
        tmp.write_text(world.model_dump_json(indent=2))
        os.replace(tmp, path)
    except (PermissionError, OSError) as e:
        # Best-effort cleanup of the temp file so we don't leave a
        # partial write behind that confuses a future load.
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise SaveError(lid, path, e) from e

    # manifest — losing the entry means the life vanishes from
    # ``aetherweave list``, which is exactly the silent-loss bug we're
    # closing. Surface as SaveError too.
    manifest = get_data_dir() / "manifest.json"
    data: list[dict[str, Any]] = []
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text())
        except Exception:
            data = []
    entry = {
        "id": lid,
        "seed": world.seed,
        "current_year": world.current_year,
        "protagonist": world.protagonist().name,
        "updated": int(time.time()),
    }
    # upsert
    data = [e for e in data if e.get("id") != lid] + [entry]
    try:
        manifest.write_text(json.dumps(data, indent=2))
    except (PermissionError, OSError) as e:
        raise SaveError(lid, manifest, e) from e
    return path


def load_world(life_id: str, *, acquire: bool = False) -> WorldState:
    """Load a life snapshot from disk.

    When ``acquire`` is True, also claim the per-life lock so a second
    process cannot ``play <same id>`` concurrently. The caller is then
    responsible for releasing the lock (see ``release_lock`` /
    ``LifeLock``). The default is False to preserve the read-only call
    sites (``aetherweave export``, ``god``, ``continue``) that never
    intended exclusive access.
    """
    path = get_data_dir() / "lives" / f"{life_id}.json"
    raw = json.loads(path.read_text())
    world = WorldState.model_validate(raw)
    if acquire:
        # Raises LifeLockedError on contention — caller surfaces it.
        acquire_lock(life_id)
    return world


def list_lives() -> list[dict[str, Any]]:
    m = get_data_dir() / "manifest.json"
    if not m.exists():
        return []
    return json.loads(m.read_text())
