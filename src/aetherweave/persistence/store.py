"""Local single-owner persistence: atomic per-life JSON snapshots, OS locks.

The authoritative index is the directory of snapshots, not the obsolete
manifest.json cache. A crash cannot commit a snapshot but lose its listing.
POSIX flock serializes cooperating processes on a persistent guard inode;
legacy lock markers are checked conservatively. Shared/network filesystems
and concurrent writers using old versions are not supported.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import tempfile
import threading
import uuid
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


def _valid_id(life_id: str) -> str:
    if type(life_id) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", life_id):
        raise ValueError("Invalid local life ID")
    return life_id


def _lock_path(life_id: str) -> Path:
    return _lives_dir() / f"{_valid_id(life_id)}.lock"


# OS descriptors, not PID files, are the lock authority. The persistent
# guard must never be unlinked while a process could hold its inode.
_held: dict[str, tuple[int, dict[str, Any], int]] = {}
_registry = threading.RLock()


def _after_fork() -> None:
    global _registry
    for fd, _, _ in _held.values():
        os.close(fd)
    _held.clear()
    _registry = threading.RLock()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork)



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
    """Claim a local life without a stale-PID check/overwrite race."""
    import fcntl
    path = _lock_path(life_id)
    key = str(path.resolve())
    guard = path.with_suffix(".guard")
    with _registry:
        if key in _held:
            raise LifeLockedError(life_id, _held[key][1])
        fd = os.open(guard, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LifeLockedError(life_id, _read_lock(path) or {}) from exc
            existing = _read_lock(path)
            if existing is not None and _holder_is_alive(existing):
                # An old-process marker does not participate in flock. Refuse
                # instead of silently conflicting with an older writer.
                if "nonce" not in existing or existing.get("host") != socket.gethostname():
                    raise LifeLockedError(life_id, existing)
            holder = {"pid": os.getpid(), "host": socket.gethostname(),
                      "acquired_at": time.time_ns(), "nonce": uuid.uuid4().hex}
            _atomic_write(path, json.dumps(holder).encode())
            _held[key] = (fd, holder.copy(), threading.get_ident())
            return holder
        except BaseException:
            os.close(fd)
            raise


def release_lock(life_id: str, holder: dict[str, Any] | None = None) -> bool:
    """Only this process's matching acquisition may release a guard."""
    path = _lock_path(life_id)
    key = str(path.resolve())
    with _registry:
        entry = _held.get(key)
        if entry is None:
            return False
        fd, current, owner_thread = entry
        if owner_thread != threading.get_ident() or (holder is not None and holder != current):
            return False
        try:
            path.unlink(missing_ok=True)
        finally:
            del _held[key]
            os.close(fd)
        return True


@contextlib.contextmanager
def _write_lock(life_id: str) -> Iterator[None]:
    with _registry:
        existing = _held.get(str(_lock_path(life_id).resolve()))
        mine = existing is not None and existing[2] == threading.get_ident()
    if mine:
        yield
    else:
        with LifeLock(life_id):
            yield


def _atomic_write(path: Path, data: bytes) -> None:
    # Unique temp and fsync before atomic commit on the same filesystem.
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
        # A directory fsync failure leaves an uncertain durability result:
        # report it rather than claim a confirmed persisted checkpoint.
        directory = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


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
    """Commit one validated snapshot using a content CAS under its OS lock.

    A new life receives a collision-resistant identifier. Existing lives can
    only be replaced by a world loaded from their exact current snapshot.
    """
    lid = _valid_id(life_id or f"life_{world.seed}_{uuid.uuid4().hex}")
    path = get_data_dir() / "lives" / f"{lid}.json"
    try:
        if getattr(world, "_historical_replay_advanced", False):
            raise ValueError("Historical library replay cannot become a live save")
        _lives_dir()
        with _write_lock(lid):
            prior = None
            token = world._local_save_token
            if path.exists():
                previous = path.read_bytes()
                old_hash = hashlib.sha256(previous).hexdigest()
                if token != (str(path.resolve()), old_hash):
                    raise ValueError("Stale or unrelated local snapshot; reload before saving")
                prior = WorldState.model_validate_json(previous)
            elif token is not None and token[0] == str(path.resolve()):
                raise ValueError("Prior local snapshot disappeared; restore explicitly")
            # Journal replay must run against the in-memory staged model BEFORE
            # serialization discards its private operation receipts. A successor
            # save is a separate branch, but its balances still derive from the
            # exact loaded source snapshot, not from an unchecked empty account.
            from aetherweave import authority
            from aetherweave.models.money import verify_transition, verify_snapshot
            financial_prior = prior
            if financial_prior is None and token is not None:
                source_path = Path(token[0])
                if (source_path.parent != _lives_dir().resolve()
                        or source_path.suffix != ".json"
                        or source_path == path.resolve()):
                    raise ValueError("Invalid source snapshot for successor")
                source_payload = source_path.read_bytes()
                if hashlib.sha256(source_payload).hexdigest() != token[1]:
                    raise ValueError("Stale source snapshot for successor")
                financial_prior = WorldState.model_validate_json(source_payload)
            verify_snapshot(world, canonical=False)
            if financial_prior is not None:
                verify_transition(financial_prior, world)
            payload = world.model_dump_json(indent=2).encode()
            candidate = WorldState.model_validate_json(payload)
            verify_snapshot(candidate, canonical=False)
            from aetherweave.simulation.shared_ambitions import validate_committed_world
            validate_committed_world(candidate)
            from aetherweave.simulation.relationship_journey import validate_committed_world as validate_journey
            from aetherweave.simulation.npc_agency import validate_committed_world as validate_agency
            validate_agency(candidate)
            validate_journey(candidate)
            from aetherweave.simulation.living_moments import validate_committed_world as validate_moments
            validate_moments(candidate)
            from aetherweave.simulation.life_actions import validate_committed_world as validate_actions
            validate_actions(candidate)
            if financial_prior is not None:
                from aetherweave.simulation.relationship_journey import verify_journey_persistence
                from aetherweave.simulation.shared_ambitions import verify_goal_persistence
                verify_journey_persistence(financial_prior, candidate)
                verify_goal_persistence(financial_prior, candidate)
                from aetherweave.simulation.npc_agency import verify_agency_persistence
                verify_agency_persistence(financial_prior, candidate)
                from aetherweave.simulation.living_moments import ORIGIN as MOMENT_ORIGIN
                from aetherweave.simulation.shared_journeys import ORIGIN as JOURNEY_ORIGIN
                from aetherweave.simulation.everyday_agency import ORIGIN as EVERYDAY_ORIGIN
                origins={MOMENT_ORIGIN,JOURNEY_ORIGIN,EVERYDAY_ORIGIN}
                # The legacy full local store has no outing writer. Preserve
                # historic moment evidence, but refuse new unauthorised records.
                if any(e.origin in origins for e in financial_prior.event_log):
                    if candidate.event_log[:len(financial_prior.event_log)]!=financial_prior.event_log:
                        raise ValueError("Persisted moment history changed")
                if any(e.origin in origins for e in candidate.event_log[len(financial_prior.event_log):]):
                    raise ValueError("Use the revision-checked conversational outing path")

            candidate._local_year_span = world._local_year_span
            candidate._local_authorization = world._local_authorization
            authority.snapshot(prior, candidate)
            if prior is not None and prior.model_dump_json() == candidate.model_dump_json():
                return path  # Do not rewrite defaults into untouched historic bytes.
            _atomic_write(path, payload)
            world._local_year_span = None
            world._local_save_token = (str(path.resolve()), hashlib.sha256(payload).hexdigest())
            for character in world.characters.values():
                character.finances._money_journal.clear()
                if hasattr(character.career, "_money_journal"):
                    character.career._money_journal.clear()
    except (OSError, ValueError, RuntimeError, LifeLockedError) as exc:
        raise SaveError(lid, path, exc) from exc
    return path


def load_world(life_id: str, *, acquire: bool = False) -> WorldState:
    """Read exact bytes. When requested, lock before reading, not afterward."""
    path = get_data_dir() / "lives" / f"{_valid_id(life_id)}.json"
    holder = acquire_lock(life_id) if acquire else None
    try:
        payload = path.read_bytes()
        world = WorldState.model_validate_json(payload)
        from aetherweave.simulation.shared_ambitions import validate_committed_world
        validate_committed_world(world)
        from aetherweave.simulation.relationship_journey import validate_committed_world as validate_journey
        from aetherweave.simulation.npc_agency import validate_committed_world as validate_agency
        validate_agency(world)
        validate_journey(world)
        from aetherweave.simulation.living_moments import validate_committed_world as validate_moments
        validate_moments(world)
        from aetherweave.simulation.life_actions import validate_committed_world as validate_actions
        validate_actions(world)
        world._local_save_token = (str(path.resolve()), hashlib.sha256(payload).hexdigest())
        from aetherweave import authority
        authority.seal(world)
        return world
    except BaseException:
        if holder is not None:
            release_lock(life_id, holder)
        raise


def list_lives() -> list[dict[str, Any]]:
    """Derive the index from authoritative atomic snapshots, never a cache.

    Report a corrupt snapshot rather than silently hide it or overwrite its
    entry. Legacy manifest files can remain for historical recovery.
    """
    result = []
    for path in sorted(_lives_dir().glob("*.json")):
        try:
            _valid_id(path.stem)
            with path.open("rb") as fh:
                payload = fh.read()
                updated = int(os.fstat(fh.fileno()).st_mtime)
            world = WorldState.model_validate_json(payload)
            from aetherweave.simulation.shared_ambitions import validate_committed_world
            validate_committed_world(world)
            from aetherweave.simulation.relationship_journey import validate_committed_world as validate_journey
            from aetherweave.simulation.npc_agency import validate_committed_world as validate_agency
            validate_agency(world)
            validate_journey(world)
            from aetherweave.simulation.living_moments import validate_committed_world as validate_moments
            validate_moments(world)
            from aetherweave.simulation.life_actions import validate_committed_world as validate_actions
            validate_actions(world)
            result.append({"id": path.stem, "seed": world.seed, "current_year": world.current_year,
                           "protagonist": world.protagonist().name, "updated": updated})
        except (OSError, ValueError, KeyError) as exc:
            raise SaveError(path.stem, path, exc) from exc
    return result
