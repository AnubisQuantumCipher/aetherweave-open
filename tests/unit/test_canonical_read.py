"""Tests for get_canonical — the SSOT 'what is true right now' MCP tool.

The whole point of get_canonical is that both Grok and Claude calling
the same tool on the same world receive the SAME structured snapshot
PLUS the SAME prose paragraph. This file pins:

  * the documented response shape (keys + nested keys),
  * that prose is a faithful function of structured state,
  * that the invariant check refuses to certify an inconsistent world,
  * that two consecutive calls on the same world return identical prose.

Persistence is sandboxed the same way as test_mcp_server.py so the
test never touches the real saves directory.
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


def _call(tool, **kwargs):
    fn = getattr(tool, "fn", None) or tool
    return fn(**kwargs)


# ----------------------------------------------------------------------
# 1. Shape contract
# ----------------------------------------------------------------------


def test_get_canonical_returns_documented_dict_shape(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=4242, name="Shape Test")
    res = _call(mcp_server.get_canonical, life_id=minted["life_id"])

    assert set(res.keys()) >= {
        "life_id",
        "state",
        "life_context",
        "prose",
        "invariants_ok",
        "invariant_violations",
    }
    assert res["life_id"] == minted["life_id"]
    assert isinstance(res["state"], dict)
    assert "protagonist" in res["state"]
    assert "world_year" in res["state"]
    assert isinstance(res["life_context"], dict)
    assert set(res["life_context"].keys()) >= {
        "status",
        "driving_cause",
        "remaining_sentence_years",
        "sentence_year_of_term",
        "sentence_total_years",
    }
    assert isinstance(res["prose"], str)
    assert res["prose"]  # non-empty
    assert isinstance(res["invariants_ok"], bool)
    assert isinstance(res["invariant_violations"], list)


# ----------------------------------------------------------------------
# 2. Prose names the protagonist
# ----------------------------------------------------------------------


def test_canonical_prose_mentions_protagonist_name(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=4243, name="Named Hero")
    res = _call(mcp_server.get_canonical, life_id=minted["life_id"])
    assert "Named Hero" in res["prose"]


# ----------------------------------------------------------------------
# 3. Incarcerated status flows into prose
# ----------------------------------------------------------------------


def test_canonical_prose_mentions_incarcerated_when_status_is_incarcerated(
    sandbox: Path,
) -> None:
    from aetherweave.models import CrimeRecord
    from aetherweave.persistence import load_world, save_world

    minted = _call(mcp_server.start_new_life, seed=4244, name="Convict")
    world = load_world(minted["life_id"])
    # Force the protagonist to be incarcerated this year: append a caught
    # conviction with a multi-year sentence whose window includes
    # current_year.
    prot = world.protagonist()
    prot.criminal_history.append(CrimeRecord(
        year=world.current_year,
        kind="arson",
        severity=0.9,
        caught=True,
        sentence_years=5,
    ))
    # Drop occupation + income so the structural invariants hold.
    prot.career.current_occupation = None
    prot.finances.set_cents("annual_income", 0)
    save_world(world, life_id=minted["life_id"])

    res = _call(mcp_server.get_canonical, life_id=minted["life_id"])
    assert res["life_context"]["status"] == "incarcerated"
    assert "incarcerated" in res["prose"]
    assert "arson" in res["prose"]
    assert res["invariants_ok"] is True


# ----------------------------------------------------------------------
# 4. No phantom partners
# ----------------------------------------------------------------------


def test_canonical_prose_does_not_invent_a_partner(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=4245, name="Loner")
    res = _call(mcp_server.get_canonical, life_id=minted["life_id"])
    # The freshly minted world has no romantic_start edge — prose MUST
    # state 'no partner' rather than invent one.
    assert "no partner" in res["prose"].lower()
    assert "partnered with" not in res["prose"]


# ----------------------------------------------------------------------
# 5. Fresh life passes all invariants
# ----------------------------------------------------------------------


def test_canonical_invariants_ok_on_fresh_life(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=4246, name="Fresh")
    res = _call(mcp_server.get_canonical, life_id=minted["life_id"])
    assert res["invariants_ok"] is True
    assert res["invariant_violations"] == []


# ----------------------------------------------------------------------
# 6. Forcing an inconsistency surfaces it
# ----------------------------------------------------------------------


def test_canonical_invariants_fail_when_incarcerated_protagonist_has_income(
    sandbox: Path,
) -> None:
    from aetherweave.models import CrimeRecord
    from aetherweave.persistence import load_world, save_world

    minted = _call(mcp_server.start_new_life, seed=4247, name="Contradiction")
    world = load_world(minted["life_id"])
    prot = world.protagonist()
    prot.criminal_history.append(CrimeRecord(
        year=world.current_year,
        kind="fraud",
        severity=0.6,
        caught=True,
        sentence_years=4,
    ))
    # Deliberately violate the SSOT: incarcerated protagonist with a wage.
    prot.career.current_occupation = None
    prot.finances.set_cents("annual_income", 7_500_000)
    save_world(world, life_id=minted["life_id"])

    res = _call(mcp_server.get_canonical, life_id=minted["life_id"])
    assert res["invariants_ok"] is False
    assert any(
        "annual_income" in v for v in res["invariant_violations"]
    ), f"expected annual_income violation, got {res['invariant_violations']!r}"


# ----------------------------------------------------------------------
# 7. Determinism — same world, same prose
# ----------------------------------------------------------------------


def test_canonical_prose_is_deterministic_across_calls(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=4248, name="Echo")
    first = _call(mcp_server.get_canonical, life_id=minted["life_id"])
    second = _call(mcp_server.get_canonical, life_id=minted["life_id"])
    assert first["prose"] == second["prose"]
    assert first["life_context"] == second["life_context"]
    assert first["invariants_ok"] == second["invariants_ok"]


# ----------------------------------------------------------------------
# 8. Extra: earned_ribbons duplicate detection
# ----------------------------------------------------------------------


def test_canonical_invariants_flag_duplicate_ribbons(sandbox: Path) -> None:
    from aetherweave.persistence import load_world, save_world

    minted = _call(mcp_server.start_new_life, seed=4249, name="Doubled")
    world = load_world(minted["life_id"])
    prot = world.protagonist()
    # Inject a duplicate ribbon id directly — bypasses the
    # AchievementNotifierAgent's append-once latch on purpose.
    prot.earned_ribbons.append("the_long_haul")
    prot.earned_ribbons.append("the_long_haul")
    save_world(world, life_id=minted["life_id"])

    res = _call(mcp_server.get_canonical, life_id=minted["life_id"])
    assert res["invariants_ok"] is False
    assert any("duplicate" in v for v in res["invariant_violations"])
