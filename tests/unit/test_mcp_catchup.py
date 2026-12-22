"""MCP catch-up middleware tests.

When autoplay is enabled and real-world time has elapsed since
``last_autoplay_at``, the read-mode MCP tools must advance the world by
the appropriate number of pending in-game years before serializing their
response. These tests pin that contract for get_state and step_year and
prove the no-op path stays free for autoplay-disabled lives.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

from aetherweave import mcp_server
from aetherweave.persistence import load_world, save_world


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    box = tmp_path / "AetherWeave"
    box.mkdir(parents=True, exist_ok=True)
    import aetherweave.persistence.store as store
    monkeypatch.setattr(store, "get_data_dir", lambda: box)
    yield box
    if box.exists():
        shutil.rmtree(box, ignore_errors=True)


def _enable_autoplay_and_backdate(
    life_id: str,
    *,
    tick_minutes: int = 15,
    ticks_ago: int = 4,
) -> int:
    """Turn autoplay on and rewind last_autoplay_at by ticks_ago * tick
    seconds. Returns the starting year for caller assertions.
    """
    world = load_world(life_id)
    world.autoplay_enabled = True
    world.autoplay_tick_minutes = tick_minutes
    world.last_autoplay_at = int(time.time()) - tick_minutes * 60 * ticks_ago
    save_world(world, life_id=life_id)
    return world.current_year


def test_get_state_applies_catchup_when_autoplay_enabled(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=201, name="Catchup Reader")
    life_id = minted["life_id"]
    starting_year = _enable_autoplay_and_backdate(life_id, ticks_ago=3)

    snap = mcp_server.get_state(life_id=life_id)
    # WHY: 3 ticks of backdated wall-clock time should turn into >=1
    # pending year (death may halt the run earlier on stochastic rolls).
    assert snap["catchup_years"] >= 1
    assert snap["catchup_years"] <= 3
    assert snap["world_year"] == starting_year + snap["catchup_years"]
    assert snap["catchup_event_count"] >= 0


def test_get_state_no_catchup_when_autoplay_disabled(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=202, name="Static Reader")
    life_id = minted["life_id"]
    # Even with a backdated last_autoplay_at, no catch-up runs when
    # autoplay is disabled (the default).
    world = load_world(life_id)
    world.last_autoplay_at = int(time.time()) - 60 * 60 * 24
    save_world(world, life_id=life_id)

    snap = mcp_server.get_state(life_id=life_id)
    assert snap["catchup_years"] == 0
    assert snap["catchup_event_count"] == 0


def test_step_year_applies_catchup_then_manual_tick(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=203, name="Stepper")
    life_id = minted["life_id"]
    starting_year = _enable_autoplay_and_backdate(life_id, ticks_ago=2)

    res = mcp_server.step_year(life_id=life_id)
    # WHY: catch-up advances by N years then the manual tick adds one
    # more (unless catch-up killed the protagonist, in which case the
    # tool surfaces the polite note path — covered by other tests).
    expected_after = starting_year + res["catchup_years"] + (
        0 if res.get("note") else 1
    )
    again = mcp_server.get_state(life_id=life_id)
    # get_state itself runs catch-up; its catchup_years should be 0 now
    # since step_year already consumed the budget.
    assert again["catchup_years"] == 0
    assert again["world_year"] == expected_after


def test_catchup_updates_last_autoplay_at(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=204, name="Stamp Witness")
    life_id = minted["life_id"]
    _enable_autoplay_and_backdate(life_id, ticks_ago=4)
    world_before = load_world(life_id)
    stamp_before = world_before.last_autoplay_at
    assert stamp_before is not None

    mcp_server.get_state(life_id=life_id)
    world_after = load_world(life_id)
    # WHY: apply_pending stamps world.last_autoplay_at to now when any
    # year advances, so the stored value must move forward.
    assert world_after.last_autoplay_at is not None
    assert world_after.last_autoplay_at > stamp_before


def test_get_state_stamps_last_viewed_at(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=205, name="Viewer")
    life_id = minted["life_id"]
    before = load_world(life_id)
    assert before.last_viewed_at is None

    mcp_server.get_state(life_id=life_id)
    after = load_world(life_id)
    assert after.last_viewed_at is not None
    assert after.last_viewed_at <= int(time.time()) + 1
