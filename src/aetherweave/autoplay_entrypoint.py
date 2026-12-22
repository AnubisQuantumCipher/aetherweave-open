"""Tick every autoplay-enabled saved life — the body of the per-minute LaunchAgent.

The companion ``aetherweave-autoplay-launchd`` installer wires this entry
point into a ``com.aetherweave.autoplay`` plist with ``StartInterval=60``
so a long-running daemon is unnecessary; launchd re-invokes the binary
every minute while the Mac is awake. Each call iterates every life in
the manifest, applies any pending background years via
``apply_pending``, and saves only when the catch-up actually advanced
the world. Lives with autoplay disabled, paused, or with no elapsed
ticks short-circuit inside ``compute_pending_years`` and cost nothing.

A single misbehaving life (corrupt JSON, locked by an active play
session, save permission error) is logged to stderr and does not
abort the loop — the next minute's tick gets a clean retry.
"""
from __future__ import annotations

import sys
import traceback
from typing import Any

from aetherweave.persistence import list_lives, load_world, save_world, try_lifelock
from aetherweave.simulation.autoplay import apply_pending


def _tick_life(entry: dict[str, Any]) -> tuple[str, int, str | None]:
    """Advance one saved life. Returns ``(life_id, years_advanced, error)``.

    ``error`` is ``None`` on success. The function never raises — every
    failure path is converted into the error string so the outer loop
    can keep walking the manifest. The whole load/tick/save sequence is
    wrapped in ``try_lifelock`` so a concurrent ``play`` session (or the
    MCP server mid-tool-call) can never see a partially-written save:
    if we can't acquire the lock we skip this tick and let the next
    LaunchAgent minute retry. Contention is reported via the ``error``
    string so the caller sees it on stderr but the exit code stays 0.
    """
    life_id = entry.get("id", "<unknown>")
    with try_lifelock(life_id) as holder:
        if holder is None:
            return (life_id, 0, "locked, skipping this tick")
        try:
            world = load_world(life_id)
        except Exception as exc:
            return (life_id, 0, f"load failed: {exc}")
        try:
            catchup_years, _events = apply_pending(world)
        except Exception as exc:
            return (life_id, 0, f"apply_pending failed: {exc}")
        if catchup_years <= 0:
            return (life_id, 0, None)
        try:
            save_world(world, life_id=life_id)
        except Exception as exc:
            return (life_id, catchup_years, f"save failed: {exc}")
        return (life_id, catchup_years, None)


def main(argv: list[str] | None = None) -> int:
    """Walk every saved life, applying pending autoplay catch-up.

    Always returns 0 — a per-minute LaunchAgent that exits non-zero gets
    rate-limited by launchd. Per-life errors are reported on stderr but
    do not change the exit status; the next minute's invocation retries
    the failing life from a clean slate.
    """
    del argv  # No flags; the per-minute cadence is owned by launchd.
    try:
        entries = list_lives()
    except Exception as exc:
        print(f"aetherweave-autoplay: list_lives failed: {exc}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return 0
    for entry in entries:
        life_id, years, err = _tick_life(entry)
        if err is not None:
            print(f"aetherweave-autoplay: {life_id}: {err}", file=sys.stderr)
            continue
        if years > 0:
            print(f"aetherweave-autoplay: {life_id} advanced {years} year(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
