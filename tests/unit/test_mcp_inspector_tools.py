"""Read-only inspector MCP tools for the content-module Character state.

The author_event classifier writes to Character fields outside the core
``_serialize_protagonist`` payload — political_office, mafia_rank,
cult_followers, paranormal_marks, body_mods, gender_identity, etc. These
four tools surface that state so an MCP client can ask "where did the
last decade leave me?" without paging the full diary. Tests run a
representative author_event for each domain, then call the matching
tool and pin the keys + types.

Sandboxed via the same get_data_dir monkeypatch pattern as
test_mcp_server.py so saves never touch the real data directory.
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


def test_political_status_surfaces_office_after_authored_election(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=201, name="Office Holder")
    life_id = minted["life_id"]
    _call(mcp_server.author_event, sandbox_confirmed=True,
          life_id=life_id,
          description="become president")

    res = _call(mcp_server.political_status, life_id=life_id)
    assert set(res.keys()) == {"life_id", "political_office", "notoriety", "fame_score"}
    assert res["life_id"] == life_id
    # Either civic_politics or career_path classifier lands "president".
    assert res["political_office"] == "president"
    assert isinstance(res["notoriety"], float)
    assert isinstance(res["fame_score"], float)
    # The election should have produced measurable fame.
    assert res["fame_score"] > 0.0


def test_mafia_status_reports_rank_and_crime_counts(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=202, name="Family Soldier")
    life_id = minted["life_id"]
    # One authored action that sets the rank …
    _call(mcp_server.author_event, sandbox_confirmed=True,
          life_id=life_id,
          description="become a made man")
    # … and a second that lays down a caught crime.
    _call(mcp_server.author_event, sandbox_confirmed=True,
          life_id=life_id,
          description="rob a bank")

    res = _call(mcp_server.mafia_status, life_id=life_id)
    assert set(res.keys()) == {
        "life_id",
        "mafia_rank",
        "criminal_record_count",
        "caught_count",
        "notoriety",
        "karma",
    }
    assert res["life_id"] == life_id
    assert isinstance(res["mafia_rank"], str)
    assert res["mafia_rank"]  # non-empty rank string
    assert isinstance(res["criminal_record_count"], int)
    assert isinstance(res["caught_count"], int)
    assert res["criminal_record_count"] >= 1
    assert res["caught_count"] >= 0
    assert res["caught_count"] <= res["criminal_record_count"]
    assert isinstance(res["notoriety"], float)
    assert isinstance(res["karma"], float)
    # Two crime-adjacent actions should leave karma negative.
    assert res["karma"] < 0.0


def test_cult_status_reports_followers_and_religion(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=203, name="Cult Founder")
    life_id = minted["life_id"]
    _call(mcp_server.author_event, sandbox_confirmed=True,
          life_id=life_id,
          description="start a cult")
    # A second action that adds paranormal marks too, so the list type
    # gets exercised with a non-empty value.
    _call(mcp_server.author_event, sandbox_confirmed=True,
          life_id=life_id,
          description="declare myself the messiah")

    res = _call(mcp_server.cult_status, life_id=life_id)
    assert set(res.keys()) == {
        "life_id",
        "religion_id",
        "cult_followers",
        "paranormal_marks",
    }
    assert res["life_id"] == life_id
    assert isinstance(res["religion_id"], str)
    assert res["religion_id"]  # founding set the religion id
    assert isinstance(res["cult_followers"], int)
    assert res["cult_followers"] >= 25  # founding seeds at least 25 followers
    assert isinstance(res["paranormal_marks"], list)
    assert res["paranormal_marks"]  # messiah added "self_proclaimed_divine"
    assert all(isinstance(m, str) for m in res["paranormal_marks"])


def test_identity_status_reports_gender_and_body_surface(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=204, name="Self Author")
    life_id = minted["life_id"]
    _call(mcp_server.author_event, sandbox_confirmed=True,
          life_id=life_id,
          description="come out as nonbinary")
    # Add a body mod so the list type gets a real entry.
    _call(mcp_server.author_event, sandbox_confirmed=True,
          life_id=life_id,
          description="get a full sleeve tattoo")

    res = _call(mcp_server.identity_status, life_id=life_id)
    assert set(res.keys()) == {
        "life_id",
        "gender_identity",
        "body_mods",
        "mental_illnesses",
        "military_service",
        "lifestyle_path",
    }
    assert res["life_id"] == life_id
    assert res["gender_identity"] == "nonbinary"
    assert isinstance(res["body_mods"], list)
    assert res["body_mods"]  # the sleeve tattoo authored above
    assert all(isinstance(m, str) for m in res["body_mods"])
    assert isinstance(res["mental_illnesses"], list)
    # military_service / lifestyle_path are nullable strings — assert the
    # type contract holds either way.
    assert res["military_service"] is None or isinstance(res["military_service"], str)
    assert res["lifestyle_path"] is None or isinstance(res["lifestyle_path"], str)
