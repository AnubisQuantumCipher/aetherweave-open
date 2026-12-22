"""Tests for the play_turn MCP tool — the one-call play loop.

play_turn composes existing primitives (catch-up, Director.run_year, the
intent parser, derive_options, the clocks/aspirations/secrets readers)
into a single dilemma-driven verb: apply the player's choice, advance
until the next meaningful decision point, return situation + stakes +
choices. These tests pin that composition contract.

Persistence is sandboxed via monkeypatching ``persistence.store.get_data_dir``
so the tests never touch the real saves directory.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from aetherweave import mcp_server


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect get_data_dir to a per-test sandbox directory."""
    box = tmp_path / "AetherWeave"
    box.mkdir(parents=True, exist_ok=True)
    import aetherweave.persistence.store as store
    monkeypatch.setattr(store, "get_data_dir", lambda: box)
    yield box
    if box.exists():
        shutil.rmtree(box, ignore_errors=True)


def _call(tool, **kwargs):
    """FastMCP wraps tool functions in a Tool object; call the underlying fn."""
    fn = getattr(tool, "fn", None) or tool
    return fn(**kwargs)


def _new_life(seed: int = 42, name: str = "Turn Tester") -> str:
    res = _call(mcp_server.start_new_life, seed=seed, name=name)
    return res["life_id"]


# -----------------------------------------------------------------------
# response contract
# -----------------------------------------------------------------------


def test_play_turn_advances_and_returns_full_turn_payload(sandbox: Path) -> None:
    life_id = _new_life()
    res = _call(mcp_server.play_turn, life_id=life_id)
    assert res["life_id"] == life_id
    assert 1 <= res["years_advanced"] <= 3
    assert len(res["narratives"]) == res["years_advanced"]
    assert all(n["narrative"] for n in res["narratives"])
    assert res["stop_reason"] == "max_years" or res["stop_reason"].startswith(
        ("decision_point:", "death")
    )
    assert res["age"] == res["protagonist"]["age"]
    # Alive turns always carry stakes + the choice menu for the next call.
    if res["stop_reason"] != "death":
        assert isinstance(res["stakes"], dict)
        assert res["choices"], "alive turn must offer choices"
        freeform = [c for c in res["choices"] if c["category"] == "freeform"]
        assert len(freeform) == 1, "free-text escape hatch is part of the contract"


def test_play_turn_headline_events_carry_ssot_provenance(sandbox: Path) -> None:
    life_id = _new_life(seed=1729)
    res = _call(mcp_server.play_turn, life_id=life_id, max_years=5)
    assert res["headline_events"], "five years of life produce at least one headline"
    for ev in res["headline_events"]:
        assert ev["origin"] != "legacy"


def test_play_turn_choice_routes_through_intent_parser(sandbox: Path) -> None:
    life_id = _new_life()
    res = _call(mcp_server.play_turn, life_id=life_id, choice="spend the year with my kids")
    assert res["action"]["category"] == "family"
    assert res["years_advanced"] >= 1


def test_play_turn_without_choice_reports_no_action(sandbox: Path) -> None:
    life_id = _new_life()
    res = _call(mcp_server.play_turn, life_id=life_id)
    assert res["action"] is None


# -----------------------------------------------------------------------
# loop control
# -----------------------------------------------------------------------


def test_play_turn_clamps_max_years(sandbox: Path) -> None:
    life_id = _new_life(seed=99)
    res = _call(mcp_server.play_turn, life_id=life_id, max_years=99)
    assert res["years_advanced"] <= 10


def test_play_turn_stops_at_first_decision_point(
    sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    life_id = _new_life(seed=7)
    monkeypatch.setattr(
        mcp_server, "_detect_decision_point", lambda pre, world, events: "forced stop"
    )
    res = _call(mcp_server.play_turn, life_id=life_id, max_years=10)
    assert res["years_advanced"] == 1
    assert res["stop_reason"] == "decision_point: forced stop"


def test_play_turn_persists_advanced_state(sandbox: Path) -> None:
    life_id = _new_life(seed=8)
    first = _call(mcp_server.play_turn, life_id=life_id, max_years=2)
    state = _call(mcp_server.get_state, life_id=life_id)
    assert state["world_year"] == first["year"]


# -----------------------------------------------------------------------
# death handling
# -----------------------------------------------------------------------


def test_play_turn_on_deceased_life_points_to_postmortem(sandbox: Path) -> None:
    from aetherweave.persistence import save_world
    from aetherweave.simulation import create_initial_world

    world = create_initial_world(seed=13, name="Gone")
    world.protagonist().death_year = world.current_year
    save_world(world, life_id="dead_life")

    res = _call(mcp_server.play_turn, life_id="dead_life")
    assert res["stop_reason"] == "deceased"
    assert res["years_advanced"] == 0
    assert "get_postmortem" in res["note"]
    assert "choices" not in res
    assert "stakes" not in res


def test_play_turn_runs_a_life_to_death_eventually(sandbox: Path) -> None:
    life_id = _new_life(seed=3, name="Mortal")
    died = False
    for _ in range(60):  # 60 turns x up to 10y covers any lifespan
        res = _call(mcp_server.play_turn, life_id=life_id, max_years=10)
        if res["stop_reason"] in ("death", "deceased"):
            died = True
            break
    assert died
    assert "choices" not in res and "stakes" not in res


# -----------------------------------------------------------------------
# decision-point detection (unit level)
# -----------------------------------------------------------------------


def test_detect_decision_point_quiet_year_returns_none(sandbox: Path) -> None:
    from aetherweave.simulation import create_initial_world

    world = create_initial_world(seed=5)
    pre = mcp_server._turn_snapshot(world)
    assert mcp_server._detect_decision_point(pre, world, events=[]) is None


def test_detect_decision_point_flags_high_signal_event(sandbox: Path) -> None:
    from aetherweave.models import Event
    from aetherweave.simulation import create_initial_world

    world = create_initial_world(seed=5)
    pre = mcp_server._turn_snapshot(world)
    ev = Event(
        year=world.current_year,
        category="social",
        title="Married the love of a lifetime",
        description="",
        tags=["marriage"],
        origin="rule:curator",
    )
    why = mcp_server._detect_decision_point(pre, world, events=[ev])
    assert why is not None and "Married" in why


def test_detect_decision_point_flags_new_ribbon(sandbox: Path) -> None:
    from aetherweave.simulation import create_initial_world

    world = create_initial_world(seed=5)
    pre = mcp_server._turn_snapshot(world)
    world.protagonist().earned_ribbons.append("some_ribbon")
    why = mcp_server._detect_decision_point(pre, world, events=[])
    assert why == "ribbon earned"
