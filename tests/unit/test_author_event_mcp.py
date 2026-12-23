"""End-to-end tests for the author_event MCP tool + karma physics.

These exercise the full path: classify the text, apply mutations, append
the Event, update karma, run the year, persist. Persistence is sandboxed
via the existing sandbox fixture pattern from test_mcp_server.py.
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


def test_author_event_records_crime_and_tanks_karma(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=101, name="Bad Karma")
    life_id = minted["life_id"]
    res = mcp_server.author_event(sandbox_confirmed=True,
        life_id=life_id,
        description="murder a man behind the gas station",
    )
    # Karma should be deeply negative after a murder.
    assert res["karma"] <= -30.0
    # Action metadata flows through.
    assert res["action"]["severity"] == "catastrophic"
    assert "murder" in res["action"]["tags"]
    # The authored event landed in the year's event list.
    authored = [e for e in res["events"] if "authored" in e["tags"]]
    assert authored, "expected the authored event to surface"
    # Protagonist snapshot reflects the karma drop.
    assert res["protagonist"]["karma"] <= -30.0


def test_author_event_charity_grows_positive_karma(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=102, name="Good Karma")
    life_id = minted["life_id"]
    # Seed some money so the charity action has something to spend.
    import aetherweave.persistence.store as store
    from aetherweave.persistence import load_world, save_world
    world = load_world(life_id)
    world.protagonist().finances.post("liquid_savings", credit=5_000_000)
    save_world(world, life_id=life_id)

    res = mcp_server.author_event(sandbox_confirmed=True,
        life_id=life_id,
        description="donate to charity for the homeless shelter",
    )
    assert res["karma"] >= 5.0
    assert res["action"]["severity"] in ("moderate", "minor")


def test_author_event_self_death_short_circuits(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=103, name="Departing")
    life_id = minted["life_id"]
    res = mcp_server.author_event(sandbox_confirmed=True,
        life_id=life_id,
        description="I die in a car crash",
    )
    assert res["death_occurred"] is True
    assert res["protagonist"]["alive"] is False
    assert res["protagonist"]["death_year"] is not None


def test_author_event_after_death_is_noop(sandbox: Path) -> None:
    minted = mcp_server.start_new_life(seed=104, name="Already Gone")
    life_id = minted["life_id"]
    mcp_server.author_event(sandbox_confirmed=True, life_id=life_id, description="I die peacefully")
    # Second call must surface a polite note, not crash.
    res2 = mcp_server.author_event(sandbox_confirmed=True, life_id=life_id, description="rob a bank")
    assert "note" in res2
    assert res2["protagonist"]["alive"] is False


def test_author_event_unmatched_prose_is_refused(sandbox: Path):
    minted = mcp_server.start_new_life(seed=105, name="Drift")
    life_id = minted["life_id"]
    path = sandbox / "lives" / f"{life_id}.json"
    before = path.read_bytes()
    with pytest.raises(ValueError, match="Ambiguous"):
        mcp_server.author_event(sandbox_confirmed=True, life_id=life_id, description="The clouds are unusually purple today")
    assert path.read_bytes() == before


def test_karma_decays_toward_zero_over_time(sandbox: Path) -> None:
    """A run of clean years drains accumulated karma back toward neutral."""
    minted = mcp_server.start_new_life(seed=106, name="Decay")
    life_id = minted["life_id"]
    mcp_server.author_event(sandbox_confirmed=True, life_id=life_id, description="murder a man")
    high_neg = mcp_server.get_state(life_id=life_id)["protagonist"]["karma"]

    # Step many neutral years.
    for _ in range(30):
        mcp_server.step_year(life_id=life_id)

    eventual = mcp_server.get_state(life_id=life_id)["protagonist"]["karma"]
    assert eventual > high_neg, (
        f"karma should decay toward 0; was {high_neg}, now {eventual}"
    )
    assert abs(eventual) < abs(high_neg)


def test_mortality_increases_with_negative_karma() -> None:
    """Direct unit check on the rules layer — bad karma raises HR."""
    from aetherweave.models import HealthState
    from aetherweave.simulation.rules.mortality import (
        compute_lifestyle_hazard_ratio,
        mortality_probability,
    )

    health = HealthState()  # default vitals
    hr_good = compute_lifestyle_hazard_ratio(health, karma=+60.0)
    hr_neutral = compute_lifestyle_hazard_ratio(health, karma=0.0)
    hr_bad = compute_lifestyle_hazard_ratio(health, karma=-60.0)
    assert hr_good < hr_neutral < hr_bad
    # And p_death follows the same direction at a fixed age.
    p_good = mortality_probability(50, health, karma=+60.0)
    p_bad = mortality_probability(50, health, karma=-60.0)
    assert p_bad > p_good



def test_author_api_requires_explicit_sandbox_opt_in(sandbox: Path):
    minted = mcp_server.start_new_life(seed=105)
    life_id = minted["life_id"]
    path = sandbox / "lives" / f"{life_id}.json"
    before = path.read_bytes()
    with pytest.raises(ValueError, match="sandbox opt-in"):
        mcp_server.author_event(life_id=life_id, description="I got married")
    assert path.read_bytes() == before
