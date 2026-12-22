"""Autoplay engine unit tests.

Pure-function coverage for compute_pending_years / apply_pending and the
enable/pause/resume/disable helpers. No LaunchAgent, no MCP layer — only
the math + state mutations.
"""
from __future__ import annotations

from aetherweave.models import Character, WorldState
from aetherweave.simulation import create_initial_world
from aetherweave.simulation.autoplay import (
    DEFAULT_MAX_YEARS_PER_CALL,
    apply_pending,
    compute_pending_years,
    disable_autoplay,
    enable_autoplay,
    pause_autoplay,
    resume_autoplay,
)


def _fresh_world(seed: int = 1) -> WorldState:
    """Direct WorldState build keeps the test independent of the seeded
    social-circle generation in create_initial_world for the pure
    compute_pending_years branches.
    """
    prot = Character(id="p", name="P", birth_year=1990, is_protagonist=True)
    return WorldState(seed=seed, current_year=2020, protagonist_id="p", characters={"p": prot})


def test_pending_zero_when_autoplay_disabled():
    ws = _fresh_world()
    ws.last_autoplay_at = 1_000_000
    assert ws.autoplay_enabled is False
    assert compute_pending_years(ws, now_unix=1_000_000 + 86_400) == 0


def test_pending_zero_when_paused():
    ws = _fresh_world()
    ws.autoplay_enabled = True
    ws.autoplay_tick_minutes = 15
    ws.last_autoplay_at = 1_000_000
    ws.paused_at = 1_000_100
    assert compute_pending_years(ws, now_unix=1_000_000 + 86_400) == 0


def test_pending_zero_when_protagonist_dead():
    ws = _fresh_world()
    ws.autoplay_enabled = True
    ws.autoplay_tick_minutes = 15
    ws.last_autoplay_at = 1_000_000
    ws.protagonist().death_year = 2024
    assert compute_pending_years(ws, now_unix=1_000_000 + 86_400) == 0


def test_pending_zero_when_last_autoplay_unset():
    ws = _fresh_world()
    ws.autoplay_enabled = True
    ws.autoplay_tick_minutes = 15
    assert ws.last_autoplay_at is None
    assert compute_pending_years(ws, now_unix=999_999_999) == 0


def test_pending_computes_floor_division():
    ws = _fresh_world()
    ws.autoplay_enabled = True
    ws.autoplay_tick_minutes = 15
    ws.last_autoplay_at = 1_000_000
    # tick = 900s. 3 ticks = 2_700s elapsed.
    assert compute_pending_years(ws, now_unix=1_000_000 + 2_700) == 3
    # Partial tick rounds down.
    assert compute_pending_years(ws, now_unix=1_000_000 + 2_900) == 3
    # Negative elapsed clamps to 0.
    assert compute_pending_years(ws, now_unix=999_000) == 0


def test_pending_caps_at_max_years():
    ws = _fresh_world()
    ws.autoplay_enabled = True
    ws.autoplay_tick_minutes = 1
    ws.last_autoplay_at = 1_000_000
    # 10_000 minutes elapsed would yield 10_000 ticks; cap is 50 by default.
    assert compute_pending_years(ws, now_unix=1_000_000 + 60 * 10_000) == DEFAULT_MAX_YEARS_PER_CALL
    # Custom cap honored.
    assert compute_pending_years(ws, now_unix=1_000_000 + 60 * 10_000, max_years=7) == 7


def test_apply_pending_advances_current_year_and_stamps():
    # Real world so the director can actually run a year through all
    # registered agents — confirms the catch-up path is structurally
    # identical to the manual path.
    ws = create_initial_world(seed=11)
    starting_year = ws.current_year
    ws.autoplay_enabled = True
    ws.autoplay_tick_minutes = 15
    ws.last_autoplay_at = 1_000_000
    now = 1_000_000 + 900 * 4  # 4 ticks
    advanced, events = apply_pending(ws, now_unix=now)
    # Engine may halt early on stochastic death; assert bounded + monotone.
    assert 1 <= advanced <= 4
    assert ws.current_year == starting_year + advanced
    assert ws.last_autoplay_at == now
    assert isinstance(events, list)


def test_apply_pending_zero_when_nothing_due():
    ws = create_initial_world(seed=12)
    ws.autoplay_enabled = True
    ws.autoplay_tick_minutes = 15
    ws.last_autoplay_at = 1_000_000
    starting_year = ws.current_year
    advanced, events = apply_pending(ws, now_unix=1_000_000 + 60)  # <1 tick
    assert advanced == 0
    assert events == []
    assert ws.current_year == starting_year
    # No advance => no re-stamp of last_autoplay_at.
    assert ws.last_autoplay_at == 1_000_000


def test_apply_pending_stops_early_on_death():
    ws = create_initial_world(seed=13)
    # Push the protagonist's age into the lethal Gompertz tail so the
    # very next tick is overwhelmingly likely to kill them.
    prot = ws.protagonist()
    prot.birth_year = ws.current_year - 110
    prot.health.vitality = 1.0
    ws.autoplay_enabled = True
    ws.autoplay_tick_minutes = 15
    ws.last_autoplay_at = 1_000_000
    # 20 ticks budget — should stop well before exhausting it.
    advanced, _ = apply_pending(ws, now_unix=1_000_000 + 900 * 20)
    assert advanced >= 1
    assert advanced <= 20
    assert ws.protagonist().death_year is not None


def test_enable_autoplay_sets_fields():
    ws = _fresh_world()
    enable_autoplay(ws, tick_minutes=30, now_unix=2_000_000)
    assert ws.autoplay_enabled is True
    assert ws.autoplay_tick_minutes == 30
    assert ws.last_autoplay_at == 2_000_000
    assert ws.paused_at is None


def test_enable_autoplay_clamps_tick_bounds():
    ws = _fresh_world()
    enable_autoplay(ws, tick_minutes=0, now_unix=1)
    assert ws.autoplay_tick_minutes == 1
    enable_autoplay(ws, tick_minutes=99_999, now_unix=2)
    assert ws.autoplay_tick_minutes == 1440


def test_enable_autoplay_clears_pause():
    ws = _fresh_world()
    ws.paused_at = 500
    enable_autoplay(ws, tick_minutes=15, now_unix=1_000)
    assert ws.paused_at is None


def test_disable_autoplay_clears_flags():
    ws = _fresh_world()
    enable_autoplay(ws, tick_minutes=15, now_unix=1_000)
    ws.paused_at = 1_100
    disable_autoplay(ws)
    assert ws.autoplay_enabled is False
    assert ws.paused_at is None


def test_pause_then_resume_protects_catchup_budget():
    ws = _fresh_world()
    enable_autoplay(ws, tick_minutes=15, now_unix=1_000_000)
    # Three ticks worth of time pass, then we pause.
    pause_autoplay(ws, now_unix=1_000_000 + 900 * 3)
    assert ws.paused_at == 1_000_000 + 900 * 3
    # While paused, no pending years accumulate even as time marches on.
    assert compute_pending_years(ws, now_unix=1_000_000 + 900 * 50) == 0
    # Resume a long time later. last_autoplay_at should slide forward by
    # the pause duration so only the pre-pause backlog remains.
    resume_autoplay(ws, now_unix=1_000_000 + 900 * 50)
    pause_duration = (900 * 50) - (900 * 3)
    assert ws.last_autoplay_at == 1_000_000 + pause_duration
    assert ws.paused_at is None
    # The 3 ticks that accrued before pause should now be pending.
    assert compute_pending_years(ws, now_unix=1_000_000 + 900 * 50) == 3


def test_pause_idempotent():
    ws = _fresh_world()
    enable_autoplay(ws, tick_minutes=15, now_unix=1_000_000)
    pause_autoplay(ws, now_unix=1_000_100)
    # Second pause must not bump paused_at forward, otherwise the budget
    # shield would leak time.
    pause_autoplay(ws, now_unix=1_000_500)
    assert ws.paused_at == 1_000_100


def test_resume_without_pause_is_safe():
    ws = _fresh_world()
    enable_autoplay(ws, tick_minutes=15, now_unix=1_000_000)
    resume_autoplay(ws, now_unix=1_000_500)
    assert ws.paused_at is None
    assert ws.last_autoplay_at == 1_000_000
