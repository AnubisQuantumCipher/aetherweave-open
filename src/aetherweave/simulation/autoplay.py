"""Background life progression — pure functions the MCP layer / LaunchAgent invoke.

When the user is away from the game, the world should keep moving.
Two cooperating models support this:
* the aetherweave-autoplay LaunchAgent ticks lives every minute while
  the Mac is awake;
* the MCP catch-up middleware (in mcp_server.py) calls apply_pending()
  on read so that lives advance even after a sleep / airplane-mode
  gap, capped at max_years per call.
Both rely on this module so the calculation is one place.
"""
from __future__ import annotations

import time
from typing import Optional

from aetherweave.models import Event, WorldState

DEFAULT_MAX_YEARS_PER_CALL: int = 50


def compute_pending_years(world: WorldState, now_unix: Optional[int] = None, *, max_years: int = DEFAULT_MAX_YEARS_PER_CALL) -> int:
    """How many in-game years are due based on wall-clock time elapsed
    since last_autoplay_at, given autoplay_tick_minutes.
    Returns 0 when autoplay is disabled, paused, or the protagonist has
    died. Capped at max_years.
    """
    if not world.autoplay_enabled:
        return 0
    if world.paused_at is not None:
        return 0
    prot = world.protagonist()
    if prot.death_year is not None:
        return 0
    if world.last_autoplay_at is None:
        # First call after autoplay was enabled — no catch-up yet.
        return 0
    now = now_unix if now_unix is not None else int(time.time())
    elapsed_seconds = max(0, now - world.last_autoplay_at)
    tick_seconds = max(60, world.autoplay_tick_minutes * 60)
    return min(max_years, elapsed_seconds // tick_seconds)


def apply_pending(world: WorldState, *, now_unix: Optional[int] = None, max_years: int = DEFAULT_MAX_YEARS_PER_CALL) -> tuple[int, list[Event]]:
    """Advance world by the number of years due, NOT persisting (the caller
    saves). Returns (years_advanced, [events_emitted_during_catchup]).

    Uses the same default_director the player-facing tools use, so a
    background-ticked year is structurally identical to a manually-stepped
    year. If the protagonist dies mid-catchup we stop early.
    """
    pending = compute_pending_years(world, now_unix=now_unix, max_years=max_years)
    if pending <= 0:
        return (0, [])
    from aetherweave.simulation import default_director
    director = default_director(world)
    events: list[Event] = []
    advanced = 0
    for _ in range(pending):
        res = director.run_year(None)
        advanced += 1
        events.extend(res.events)
        if res.death_occurred:
            break
    world.last_autoplay_at = now_unix if now_unix is not None else int(time.time())
    return (advanced, events)


def enable_autoplay(world: WorldState, *, tick_minutes: int = 15, now_unix: Optional[int] = None) -> None:
    """Switch autoplay ON for this world. Stamps last_autoplay_at to now
    so the first catch-up starts counting from this moment, not from epoch.
    """
    world.autoplay_enabled = True
    world.autoplay_tick_minutes = max(1, min(1440, tick_minutes))
    world.last_autoplay_at = now_unix if now_unix is not None else int(time.time())
    world.paused_at = None


def disable_autoplay(world: WorldState) -> None:
    world.autoplay_enabled = False
    world.paused_at = None


def pause_autoplay(world: WorldState, *, now_unix: Optional[int] = None) -> None:
    """Soft-pause without disabling — counts down resumption credit."""
    if world.paused_at is None:
        world.paused_at = now_unix if now_unix is not None else int(time.time())


def resume_autoplay(world: WorldState, *, now_unix: Optional[int] = None) -> None:
    """Resume — shift last_autoplay_at forward by the pause duration so
    time spent paused doesn't burn through catch-up budget."""
    now = now_unix if now_unix is not None else int(time.time())
    if world.paused_at is not None and world.last_autoplay_at is not None:
        pause_duration = max(0, now - world.paused_at)
        world.last_autoplay_at += pause_duration
    world.paused_at = None


__all__ = [
    "DEFAULT_MAX_YEARS_PER_CALL",
    "apply_pending",
    "compute_pending_years",
    "disable_autoplay",
    "enable_autoplay",
    "pause_autoplay",
    "resume_autoplay",
]
