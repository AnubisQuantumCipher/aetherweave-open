"""Tests for the get_recap MCP tool.

get_recap answers "what has she been up to?" — it advances any pending
background time via autoplay.apply_pending, then summarizes the events
since the player last looked. Persistence is sandboxed via the same
monkeypatch pattern used by test_mcp_server.py / test_author_event_mcp.py.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from aetherweave import mcp_server


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    box = tmp_path / "AetherWeave"
    box.mkdir(parents=True, exist_ok=True)
    import aetherweave.persistence.store as store
    monkeypatch.setattr(store, "get_data_dir", lambda: box)
    yield box
    if box.exists():
        shutil.rmtree(box, ignore_errors=True)


def test_get_recap_fresh_life_no_autoplay_returns_zero_catchup(sandbox: Path) -> None:
    """Brand-new life, autoplay never enabled: catchup_years must be 0."""
    minted = mcp_server.start_new_life(seed=701, name="Quiet Soul")
    life_id = minted["life_id"]
    recap = mcp_server.get_recap(life_id=life_id)
    assert recap["years_advanced_during_catchup"] == 0
    assert recap["life_id"] == life_id
    assert recap["alive"] is True
    assert recap["current_year"] == minted["year"]


def test_get_recap_with_autoplay_advances_time(sandbox: Path) -> None:
    """Autoplay-enabled life with simulated wall-clock advance must
    register > 0 catchup years inside get_recap."""
    from aetherweave.persistence import load_world, save_world

    minted = mcp_server.start_new_life(seed=702, name="Busy Bee")
    life_id = minted["life_id"]
    # Enable autoplay and rewind last_autoplay_at so apply_pending sees a
    # large backlog when get_recap calls it. tick_minutes=15 → 900s/year,
    # so 1 hour of "elapsed" time buys 4 in-game years.
    world = load_world(life_id)
    world.autoplay_enabled = True
    world.autoplay_tick_minutes = 15
    import time as _time
    world.last_autoplay_at = int(_time.time()) - 3600
    save_world(world, life_id=life_id)

    recap = mcp_server.get_recap(life_id=life_id)
    assert recap["years_advanced_during_catchup"] > 0
    # And the world's current_year must have advanced by that amount.
    assert recap["current_year"] >= minted["year"] + recap["years_advanced_during_catchup"]


def test_get_recap_narrative_mentions_protagonist_and_is_non_empty(sandbox: Path) -> None:
    """The narrative paragraph must name-check the protagonist and have
    content, regardless of whether anything happened during catchup."""
    minted = mcp_server.start_new_life(seed=703, name="Lyra Vance")
    life_id = minted["life_id"]
    recap = mcp_server.get_recap(life_id=life_id)
    assert recap["narrative"], "narrative should be non-empty"
    assert "Lyra Vance" in recap["narrative"]
    assert len(recap["narrative"]) <= 600


def test_get_recap_headlines_capped_at_five(sandbox: Path) -> None:
    """Even after a long catch-up burst, the headline list must not exceed 5."""
    from aetherweave.persistence import load_world, save_world

    minted = mcp_server.start_new_life(seed=704, name="Cascade")
    life_id = minted["life_id"]
    world = load_world(life_id)
    world.autoplay_enabled = True
    world.autoplay_tick_minutes = 1  # 60s/year → big backlog for one hour
    import time as _time
    world.last_autoplay_at = int(_time.time()) - 7200  # 2h budget
    save_world(world, life_id=life_id)

    recap = mcp_server.get_recap(life_id=life_id)
    assert len(recap["headline_events"]) <= 5
