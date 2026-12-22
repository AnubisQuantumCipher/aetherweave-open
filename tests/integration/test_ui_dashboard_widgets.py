"""Pilot integration test for the OCEAN radar + LifeSparkline widgets.

The dashboard gained two new visualisation slots in compose():

* ``#ocean-radar`` — Braille pentagon driven by the protagonist's
  Big-Five trait projection.
* ``#sparkline-vitality`` / ``#sparkline-stress`` — per-year time
  series widgets fed from ``self._vitality_history`` /
  ``self._stress_history`` which the App appends to on every
  ``YearResult``.

This test mirrors the smoke pilot in ``/tmp/aw_playtest/06_tui_pilot.py``:
boot the App with the deterministic seed used elsewhere, step four
years via the ``s`` binding, and assert the new history list has
exactly four samples. The SVG snapshot is saved beside the playtest
artefacts so it can be eyeballed when the dashboard layout shifts.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from aetherweave.ui.app import AetherWeaveApp
from aetherweave.ui.widgets import LifeSparkline, OceanRadar

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

_SCREENSHOT_DIR = Path("/tmp/aw_playtest")


async def test_dashboard_widgets_render_and_track_history() -> None:
    _SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    app = AetherWeaveApp(seed=1729)

    async with app.run_test(size=(160, 48)) as pilot:
        await pilot.pause()

        # Histories start empty on a fresh world — the radar still
        # paints (default reactive value) but the sparklines have no
        # samples yet.
        assert app._vitality_history == []
        assert app._stress_history == []

        for _ in range(4):
            await pilot.press("s")
            await pilot.pause()

        app.save_screenshot(
            path=str(_SCREENSHOT_DIR),
            filename="post_evolve_dashboard.svg",
        )

        assert len(app._vitality_history) == 4, (
            f"expected 4 vitality samples after 4 steps, "
            f"got {len(app._vitality_history)}"
        )
        assert len(app._stress_history) == 4

        years = [y for y, _ in app._vitality_history]
        assert years == sorted(years), "vitality history years must be monotonic"
        assert all(
            isinstance(v, float) and 0.0 <= v <= 100.0
            for _, v in app._vitality_history
        ), "vitality samples must be valid 0..100 floats"

        # Widgets are mounted and reflect the latest data.
        radar = app.query_one("#ocean-radar", OceanRadar)
        assert radar.values == app.world.protagonist().traits.to_ocean_unit()

        vitality_line = app.query_one("#sparkline-vitality", LifeSparkline)
        stress_line = app.query_one("#sparkline-stress", LifeSparkline)
        assert len(vitality_line.data) == 4
        assert len(stress_line.data) == 4
        assert vitality_line.years == years
