"""MCP autoplay control tools — set_autoplay / pause_life / resume_life.

These tools live next to get_state in mcp_server.py and let a remote
chat client flip background life progression, soft-pause it, and resume
it without losing accumulated catch-up budget. The underlying autoplay
helpers (enable_autoplay / disable_autoplay / pause_autoplay /
resume_autoplay) already have direct unit coverage in
test_autoplay_engine.py — these tests pin the MCP-layer contract:
* the right helper is called,
* the world is persisted after each call,
* the returned payload shape matches what a remote client will see.

Sandboxed via the same get_data_dir monkeypatch pattern as
test_mcp_server.py so saves never touch the real data directory.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from aetherweave import mcp_server
from aetherweave.persistence import load_world


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    box = tmp_path / "AetherWeave"
    box.mkdir(parents=True, exist_ok=True)
    import aetherweave.persistence.store as store
    monkeypatch.setattr(store, "get_data_dir", lambda: box)
    yield box
    if box.exists():
        shutil.rmtree(box, ignore_errors=True)


def _call(tool, **kwargs):
    fn = getattr(tool, "fn", None) or tool
    return fn(**kwargs)


def _new_life(seed: int, name: str) -> str:
    minted = _call(mcp_server.start_new_life, seed=seed, name=name)
    return minted["life_id"]


def test_set_autoplay_enabled_flips_flag_and_stamps_last_autoplay_at(sandbox: Path) -> None:
    life_id = _new_life(seed=301, name="Autoplay Subject")

    # Fresh life starts with autoplay off and no last_autoplay_at stamp.
    pre = load_world(life_id)
    assert pre.autoplay_enabled is False
    assert pre.last_autoplay_at is None

    res = _call(mcp_server.set_autoplay, life_id=life_id, enabled=True, tick_minutes=30)
    assert set(res.keys()) == {
        "life_id",
        "autoplay_enabled",
        "autoplay_tick_minutes",
        "last_autoplay_at",
    }
    assert res["life_id"] == life_id
    assert res["autoplay_enabled"] is True
    assert res["autoplay_tick_minutes"] == 30
    # enable_autoplay stamps last_autoplay_at to the current wall clock,
    # so we just assert it now exists and is a positive int.
    assert isinstance(res["last_autoplay_at"], int)
    assert res["last_autoplay_at"] > 0

    # Persisted to disk — a fresh load sees the new flags.
    persisted = load_world(life_id)
    assert persisted.autoplay_enabled is True
    assert persisted.autoplay_tick_minutes == 30
    assert persisted.last_autoplay_at == res["last_autoplay_at"]


def test_set_autoplay_disabled_flips_flag_back(sandbox: Path) -> None:
    life_id = _new_life(seed=302, name="Toggle Subject")
    _call(mcp_server.set_autoplay, life_id=life_id, enabled=True, tick_minutes=15)

    res = _call(mcp_server.set_autoplay, life_id=life_id, enabled=False)
    assert res["autoplay_enabled"] is False
    persisted = load_world(life_id)
    assert persisted.autoplay_enabled is False
    # disable_autoplay also clears any paused_at marker.
    assert persisted.paused_at is None


def test_set_autoplay_tick_minutes_clamps_to_band(sandbox: Path) -> None:
    life_id = _new_life(seed=303, name="Clamp Subject")

    # Below the lower bound clamps up to 1.
    res_lo = _call(mcp_server.set_autoplay, life_id=life_id, enabled=True, tick_minutes=0)
    assert res_lo["autoplay_tick_minutes"] == 1

    # Above the upper bound clamps down to 1440 (one day).
    res_hi = _call(mcp_server.set_autoplay, life_id=life_id, enabled=True, tick_minutes=99_999)
    assert res_hi["autoplay_tick_minutes"] == 1440

    # In-band values pass through untouched.
    res_mid = _call(mcp_server.set_autoplay, life_id=life_id, enabled=True, tick_minutes=60)
    assert res_mid["autoplay_tick_minutes"] == 60


def test_pause_life_stamps_paused_at(sandbox: Path) -> None:
    life_id = _new_life(seed=304, name="Pause Subject")
    _call(mcp_server.set_autoplay, life_id=life_id, enabled=True, tick_minutes=15)

    res = _call(mcp_server.pause_life, life_id=life_id)
    assert set(res.keys()) == {"life_id", "paused_at"}
    assert res["life_id"] == life_id
    assert isinstance(res["paused_at"], int)
    assert res["paused_at"] > 0

    persisted = load_world(life_id)
    assert persisted.paused_at == res["paused_at"]


def test_resume_life_clears_paused_at_and_shifts_last_autoplay_at(sandbox: Path) -> None:
    life_id = _new_life(seed=305, name="Resume Subject")
    _call(mcp_server.set_autoplay, life_id=life_id, enabled=True, tick_minutes=15)
    _call(mcp_server.pause_life, life_id=life_id)

    pre = load_world(life_id)
    assert pre.paused_at is not None
    last_autoplay_before = pre.last_autoplay_at
    assert last_autoplay_before is not None

    res = _call(mcp_server.resume_life, life_id=life_id)
    assert set(res.keys()) == {"life_id", "paused_at", "last_autoplay_at"}
    assert res["life_id"] == life_id
    assert res["paused_at"] is None
    # last_autoplay_at must be >= the pre-resume value because the pause
    # duration is added forward; equality is allowed when the pause is
    # zero seconds.
    assert isinstance(res["last_autoplay_at"], int)
    assert res["last_autoplay_at"] >= last_autoplay_before

    persisted = load_world(life_id)
    assert persisted.paused_at is None
    assert persisted.last_autoplay_at == res["last_autoplay_at"]


def test_pause_resume_cycle_shifts_last_autoplay_at_by_pause_duration(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pause/resume cycle that lasts N seconds must push last_autoplay_at
    forward by N seconds — that is the contract that protects catch-up
    budget from being burned while the player is away.
    """
    life_id = _new_life(seed=306, name="Budget Subject")

    # Drive the clock through the autoplay module so the test is
    # deterministic and not flaky on slow machines.
    import aetherweave.simulation.autoplay as autoplay
    clock = [1_700_000_000]

    def fake_time() -> float:
        return clock[0]

    monkeypatch.setattr(autoplay.time, "time", fake_time)

    _call(mcp_server.set_autoplay, life_id=life_id, enabled=True, tick_minutes=15)
    before = load_world(life_id)
    last_autoplay_at_before = before.last_autoplay_at
    assert last_autoplay_at_before == 1_700_000_000

    # 100s on the wall clock pass, then the user pauses.
    clock[0] = 1_700_000_100
    _call(mcp_server.pause_life, life_id=life_id)
    paused_world = load_world(life_id)
    assert paused_world.paused_at == 1_700_000_100

    # 250s elapse while paused. Pause duration = 250s.
    clock[0] = 1_700_000_350
    _call(mcp_server.resume_life, life_id=life_id)

    resumed = load_world(life_id)
    assert resumed.paused_at is None
    # last_autoplay_at slides forward by the pause duration (250s).
    assert resumed.last_autoplay_at == last_autoplay_at_before + 250
