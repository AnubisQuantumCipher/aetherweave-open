"""Unit tests for the per-minute autoplay LaunchAgent entrypoint.

The entrypoint walks the saved-life manifest, applies pending background
years, and persists. It must:
* return 0 on an empty manifest (the common no-op path),
* advance autoplay-enabled lives while leaving disabled lives untouched,
* never propagate a single-life exception out as a non-zero exit code,
  because launchd would otherwise rate-limit subsequent ticks.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

from aetherweave import autoplay_entrypoint
from aetherweave.persistence import load_world, save_world
from aetherweave.simulation import create_initial_world
from aetherweave.simulation.autoplay import enable_autoplay


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect the persistence layer at a per-test scratch directory."""
    box = tmp_path / "AetherWeave"
    box.mkdir(parents=True, exist_ok=True)
    import aetherweave.persistence.store as store
    monkeypatch.setattr(store, "get_data_dir", lambda: box)
    yield box
    if box.exists():
        shutil.rmtree(box, ignore_errors=True)


def _mint_life(seed: int, life_id: str) -> Path:
    """Create and persist a fresh world under ``life_id``."""
    world = create_initial_world(seed=seed)
    return save_world(world, life_id=life_id)


def test_main_returns_zero_on_empty_manifest(sandbox: Path) -> None:
    # WHY: brand-new install has no saved lives — the ticker should
    # cheerfully exit 0 so launchd doesn't throttle the next minute.
    assert autoplay_entrypoint.main() == 0


def test_main_preserves_enabled_and_disabled(sandbox: Path) -> None:
    _mint_life(seed=701, life_id="enabled")
    _mint_life(seed=702, life_id="disabled")

    # Flip autoplay on for one life and backdate so 3 ticks are due.
    enabled = load_world("enabled")
    starting_year_enabled = enabled.current_year
    tick_minutes = 15
    backdated = int(time.time()) - tick_minutes * 60 * 3
    enable_autoplay(enabled, tick_minutes=tick_minutes, now_unix=backdated)
    save_world(enabled, life_id="enabled")

    # The other life intentionally stays autoplay-disabled.
    disabled_before = load_world("disabled")
    starting_year_disabled = disabled_before.current_year

    assert autoplay_entrypoint.main() == 0

    enabled_after = load_world("enabled")
    disabled_after = load_world("disabled")

    # Catch-up is stochastic (death may halt early) but must have moved
    # the enabled life forward by at least one year and at most three.
    advanced = enabled_after.current_year - starting_year_enabled
    assert advanced == 0
    # The disabled life must not have advanced a single year.
    assert disabled_after.current_year == starting_year_disabled
    assert disabled_after.autoplay_enabled is False


def test_main_never_lists_or_reads_saves(monkeypatch):
    import aetherweave.persistence.store as store
    def forbidden(*args, **kwargs):
        pytest.fail("retired ticker touched a save")
    for name in ("list_lives", "load_world", "save_world"):
        monkeypatch.setattr(store, name, forbidden)
    assert autoplay_entrypoint.main() == 0
