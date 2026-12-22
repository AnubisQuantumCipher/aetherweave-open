"""Tests for the AetherWeave MCP server.

The server exposes the game's user verbs as MCP tools (start_new_life,
step_year, submit_action, get_state, get_postmortem, etc.). These tests
don't speak the MCP wire protocol — they call the underlying tool
functions directly to pin the data contract a remote client would see.

Persistence is sandboxed via monkeypatching ``persistence.store.get_data_dir``
so the test never touches the real saves directory.
"""
from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from starlette.testclient import TestClient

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


def _make_dead_parent_world_with_child():
    from aetherweave.models import Character, Relationship, TraitVector, WorldState

    parent = Character(
        id="parent",
        name="Dead Parent",
        birth_year=1980,
        death_year=2040,
        is_protagonist=True,
        traits=TraitVector(),
    )
    child = Character(
        id="child_a",
        name="Heir A",
        birth_year=2020,
        is_protagonist=False,
        traits=TraitVector(),
    )
    world = WorldState(
        seed=123,
        current_year=2041,
        protagonist_id="parent",
        characters={"parent": parent, "child_a": child},
    )
    for src, dst in (("parent", "child_a"), ("child_a", "parent")):
        world.graph.upsert(Relationship(
            from_id=src,
            to_id=dst,
            affection=80.0,
            trust=80.0,
            last_interact_year=2020,
            salience=3.0,
            history=[{
                "year": 2020,
                "kind": "parent_child",
                "delta_aff": 0.0,
                "delta_trust": 0.0,
                "summary": "parent-child bond formed at birth",
            }],
        ))
    return world


# -----------------------------------------------------------------------
# tool surface
# -----------------------------------------------------------------------


def test_server_info_reports_zero_lives_in_sandbox(sandbox: Path) -> None:
    info = _call(mcp_server.server_info)
    assert info["server"] == "aetherweave-mcp"
    assert info["lives_on_disk"] == 0
    assert "start_new_life" in info["tools"]
    assert "run_balance_audit" in info["tools"]


def test_start_new_life_returns_life_id_and_initial_snapshot(sandbox: Path) -> None:
    res = _call(mcp_server.start_new_life, seed=42, name="Test Subject")
    assert res["seed"] == 42
    assert res["life_id"].startswith("life_42_")
    prot = res["protagonist"]
    assert prot["name"] == "Test Subject"
    assert prot["alive"] is True
    assert prot["age"] == 5  # default birth_year 1995, current_year 2000
    assert prot["death_year"] is None


def test_list_challenges_surfaces_catalog_for_remote_clients(sandbox: Path) -> None:
    challenges = _call(mcp_server.list_challenges)
    ids = {entry["id"] for entry in challenges}
    assert "rags_to_riches" in ids
    assert "born_to_privilege" in ids
    assert all(entry["title"] and entry["description"] for entry in challenges)


def test_start_new_life_can_apply_challenge_mode(sandbox: Path) -> None:
    res = _call(
        mcp_server.start_new_life,
        seed=42,
        name="Challenged",
        challenge_id="rags_to_riches",
    )
    assert res["challenge"]["id"] == "rags_to_riches"
    assert res["protagonist"]["name"] == "Challenged"

    snap = _call(mcp_server.get_state, life_id=res["life_id"])
    assert snap["challenge"]["id"] == "rags_to_riches"


def test_start_new_life_rejects_unknown_challenge(sandbox: Path) -> None:
    with pytest.raises(ValueError, match="unknown challenge"):
        _call(mcp_server.start_new_life, seed=42, challenge_id="no_such_challenge")


def test_list_lives_surfaces_the_minted_save(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=7, name="Listed")
    lives = _call(mcp_server.list_lives)
    ids = [entry["life_id"] for entry in lives]
    assert minted["life_id"] in ids


def test_get_state_does_not_advance_year(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=11)
    year_before = minted["year"]
    snap = _call(mcp_server.get_state, life_id=minted["life_id"])
    assert snap["world_year"] == year_before


def test_step_year_advances_and_persists(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=22)
    life_id = minted["life_id"]
    res = _call(mcp_server.step_year, life_id=life_id)
    assert res["year"] == minted["year"]
    assert res["narrative"]
    # The protagonist snapshot in the response reflects the advanced year.
    assert res["protagonist"]["age"] >= minted["protagonist"]["age"] + 1
    # And the save survives a fresh get_state.
    again = _call(mcp_server.get_state, life_id=life_id)
    assert again["world_year"] == minted["year"] + 1


def test_submit_action_records_a_decision_event(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=33)
    life_id = minted["life_id"]
    res = _call(mcp_server.submit_action,
                life_id=life_id,
                description="start a cult")
    decisions = [e for e in res["events"] if e["category"] == "decision"]
    assert decisions, f"expected a decision event from a typed action: {res['events']!r}"
    assert "start a cult" in decisions[0]["description"]
    # The category parser should classify "start a cult" as custom.
    assert res["action"]["category"] == "custom"


def test_submit_action_freeform_categorises_via_parse_intent(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=34)
    life_id = minted["life_id"]
    res = _call(mcp_server.submit_action,
                life_id=life_id,
                description="move to Antarctica for the open sky")
    assert res["action"]["category"] == "move"


def test_fast_forward_stops_on_cap(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=55)
    res = _call(mcp_server.fast_forward, life_id=minted["life_id"], years=999)
    # The 20-year cap pins runaway requests.
    assert res["years_advanced"] <= 20


def test_available_actions_renders_menu_with_custom_freeform(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=66)
    res = _call(mcp_server.available_actions, life_id=minted["life_id"])
    kinds = {o["kind"] for o in res["options"]}
    assert "freeform" in kinds  # the Custom… escape hatch is always offered
    assert any(o["category"] in {"family", "social"} for o in res["options"])


def test_step_year_after_death_returns_note_not_crash(sandbox: Path) -> None:
    """Run until death (force it by ageing past the engine's 105 cap), then
    step_year must return a polite 'already dead' note rather than raising.
    """
    from aetherweave.simulation import create_initial_world

    # Build a deceased-at-construction world directly so we don't burn 80
    # ticks in a unit test.
    world = create_initial_world(seed=77)
    world.current_year = world.protagonist().birth_year + 110  # past hard cap
    # Save it manually under a deterministic id.
    from aetherweave.persistence import save_world
    path = save_world(world)
    life_id = path.stem

    # One step kicks the death-event loop.
    _call(mcp_server.step_year, life_id=life_id)
    # If the first step didn't kill them outright, a second one MUST find
    # them already dead and route through the polite branch.
    res2 = _call(mcp_server.step_year, life_id=life_id)
    assert "note" in res2 or res2["protagonist"]["alive"] is False


def test_get_postmortem_returns_chapters_after_death(sandbox: Path) -> None:
    """Force a death, then get_postmortem returns the chapter narration."""
    from aetherweave.persistence import save_world
    from aetherweave.simulation import create_initial_world

    world = create_initial_world(seed=88)
    prot = world.protagonist()
    prot.death_year = world.current_year + 1
    world.current_year = prot.death_year + 1
    path = save_world(world)

    res = _call(mcp_server.get_postmortem, life_id=path.stem)
    assert res.get("error") is None
    assert res["lifespan_years"] >= 0
    assert isinstance(res["chapters"], list)
    assert len(res["chapters"]) >= 5  # five eras


def test_eligible_children_and_continue_as_child_create_new_life(sandbox: Path) -> None:
    from aetherweave.persistence import save_world

    world = _make_dead_parent_world_with_child()
    source = save_world(world)

    eligible = _call(mcp_server.eligible_children, life_id=source.stem)
    assert eligible["eligible_children"][0]["id"] == "child_a"

    continued = _call(
        mcp_server.continue_as_child,
        life_id=source.stem,
        child_id="child_a",
        inheritance_rate=0.25,
    )
    assert continued["source_life_id"] == source.stem
    assert continued["life_id"] != source.stem
    assert continued["protagonist"]["id"] == "child_a"
    assert continued["protagonist"]["alive"] is True


def test_get_diary_returns_structured_payload(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=91, name="Diary Subject")
    _call(mcp_server.step_year, life_id=minted["life_id"])

    diary = _call(mcp_server.get_diary, life_id=minted["life_id"])
    assert diary["protagonist"]["name"] == "Diary Subject"
    assert isinstance(diary["events"], list)
    json.dumps(diary)


def test_export_visuals_returns_paths_or_install_hint(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=92, name="Viz Subject")
    res = _call(mcp_server.export_visuals, life_id=minted["life_id"])

    if res["status"] == "missing_dependency":
        assert "uv sync --extra viz" in res["hint"]
    else:
        assert res["status"] == "ok"
        assert set(res["artifacts"]) == {"life_curves", "event_timeline", "family_tree"}
        assert all(Path(path).exists() for path in res["artifacts"].values())


def test_god_view_summarizes_saved_lives(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=93, name="Browse Me")

    res = _call(mcp_server.god_view)
    ids = [entry["life_id"] for entry in res["lives"]]
    assert minted["life_id"] in ids
    assert res["total_lives"] == 1


def test_run_headless_sim_is_bounded_and_returns_compact_rows(sandbox: Path) -> None:
    res = _call(mcp_server.run_headless_sim, seed=94, lives=2, years=3)
    assert res["lives_requested"] == 2
    assert res["years_per_life"] == 3
    assert len(res["lives"]) == 2
    assert all("final_year" in row for row in res["lives"])


def test_run_strategy_harness_returns_aggregate_without_dirty_repo(sandbox: Path) -> None:
    res = _call(
        mcp_server.run_strategy_harness,
        strategies=["balanced"],
        lives_per=1,
        years=3,
        seed=95,
    )
    assert res["_meta"]["total_lives"] == 1
    assert "balanced" in res["strategies"]
    assert "aggregate" in res["strategies"]["balanced"]


def test_run_balance_audit_returns_markdown_report_without_dirty_repo(sandbox: Path) -> None:
    res = _call(
        mcp_server.run_balance_audit,
        seed_base=96,
        lives_per=1,
        years=3,
        strategies=["balanced"],
        max_report_chars=4000,
    )
    assert res["determinism_passed"] is True
    assert res["rows"] == 1
    assert "AetherWeave Internal Audit" in res["report_markdown"]


def test_get_state_handles_missing_life(sandbox: Path) -> None:
    """An unknown life_id surfaces as a ValueError the MCP layer will
    turn into a tool error message."""
    with pytest.raises(ValueError, match="no saved life"):
        _call(mcp_server.get_state, life_id="life_does_not_exist")


# -----------------------------------------------------------------------
# entry point
# -----------------------------------------------------------------------


@pytest.mark.parametrize("transport", ["sse", "streamable-http"])
@pytest.mark.parametrize("token", [None, "legacy-synthetic-token"])
def test_main_refuses_remote_transport_regardless_of_token(monkeypatch, capsys, transport, token):
    if token is None:
        monkeypatch.delenv("AETHERWEAVE_MCP_TOKEN", raising=False)
    else:
        monkeypatch.setenv("AETHERWEAVE_MCP_TOKEN", token)
    monkeypatch.setattr(mcp_server.mcp, "run", lambda *a, **k: pytest.fail("remote server launched"))
    assert mcp_server.main(["--transport", transport]) == 2
    assert "retired" in capsys.readouterr().err


@pytest.mark.parametrize("flag", ["--token-file", "--public-url", "--allowed-host", "--allowed-origin"])
def test_legacy_remote_options_rejected(flag):
    with pytest.raises(SystemExit) as exc:
        mcp_server.main(["--transport", "streamable-http", flag, "synthetic"])
    assert exc.value.code == 2


def test_remote_app_factories_refuse():
    with pytest.raises(RuntimeError, match="retired"):
        mcp_server.mcp.streamable_http_app()
    with pytest.raises(RuntimeError, match="retired"):
        mcp_server.mcp.sse_app()


def test_main_stdio_skips_token_gate(monkeypatch) -> None:
    monkeypatch.delenv("AETHERWEAVE_MCP_TOKEN", raising=False)
    called = {}
    monkeypatch.setattr(mcp_server.mcp, "run", lambda transport: called.setdefault("transport", transport))
    rc = mcp_server.main(["--transport", "stdio"])
    assert rc == 0
    assert called["transport"] == "stdio"


# -----------------------------------------------------------------------
# Fog of Self surfaces
# -----------------------------------------------------------------------

_FOG_AXES = {"warmth", "control", "virtue"}


def test_get_canonical_includes_self_perception(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=42, name="Mirror")
    life_id = minted["life_id"]
    _call(mcp_server.fast_forward, life_id=life_id, years=40)
    canon = _call(mcp_server.get_canonical, life_id=life_id)
    sp = canon["self_perception"]
    assert 0.0 <= sp["self_fog"] <= 1.0
    assert set(sp["axes"]) == _FOG_AXES
    for axis, vals in sp["axes"].items():
        assert {"believes", "truth", "divergence"} <= set(vals)
        assert 0.0 <= vals["believes"] <= 1.0
        assert 0.0 <= vals["truth"] <= 1.0
    # The fog block never breaks the SSOT contract on the prose.
    assert canon["invariants_ok"] is True


def test_self_knowledge_tool_contract(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=7, name="Know Thyself")
    life_id = minted["life_id"]
    _call(mcp_server.fast_forward, life_id=life_id, years=45)
    sk = _call(mcp_server.self_knowledge, life_id=life_id)
    assert 0.0 <= sk["self_fog"] <= 1.0
    assert sk["band"] in {
        "clear-eyed", "a little self-deception",
        "hazy about themselves", "a stranger to themselves",
    }
    assert set(sk["axes"]) == _FOG_AXES
    for vals in sk["axes"].values():
        assert vals["reading"]  # non-empty human reading
    assert sk["most_deluded_about"] in (_FOG_AXES | {None})


# -----------------------------------------------------------------------
# Generative-NPC cognition surfaces
# -----------------------------------------------------------------------

_READ_AXES = {"warmth", "reliability", "standing", "danger"}


def test_get_canonical_includes_how_others_see_me(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=42, name="Seen")
    life_id = minted["life_id"]
    _call(mcp_server.fast_forward, life_id=life_id, years=40)
    canon = _call(mcp_server.get_canonical, life_id=life_id)
    block = canon["how_others_see_me"]
    assert 0.0 <= block["read_divergence"] <= 1.0
    assert set(block["truth"]) == _READ_AXES
    # The room's belief is either absent (no reads yet) or a full axis map.
    assert block["the_room_believes"] is None or set(block["the_room_believes"]) == _READ_AXES
    assert canon["invariants_ok"] is True


def test_how_they_see_me_tool_contract(sandbox: Path) -> None:
    minted = _call(mcp_server.start_new_life, seed=7, name="Mirror Out")
    life_id = minted["life_id"]
    _call(mcp_server.fast_forward, life_id=life_id, years=45)
    seen = _call(mcp_server.how_they_see_me, life_id=life_id)
    assert 0.0 <= seen["read_divergence"] <= 1.0
    assert seen["band"] in {
        "seen as they are", "mostly understood",
        "widely misjudged", "a mystery to everyone",
    }
    assert seen["most_misjudged_about"] in (_READ_AXES | {None})
    # Individual reads carry a name + a confidence + a full axis map.
    for ind in seen["individual_reads"]:
        assert ind["who"]
        assert 0.0 <= ind["confidence"] <= 1.0
        assert set(ind["reads"]) == _READ_AXES


# -----------------------------------------------------------------------
# Tool annotations (approval-aware clients auto-allow reads)
# -----------------------------------------------------------------------

def test_read_only_tools_are_annotated_and_mutations_are_not() -> None:
    import asyncio

    tools = {t.name: t for t in asyncio.run(mcp_server.mcp.list_tools())}

    def is_read_only(name: str) -> bool:
        ann = tools[name].annotations
        return bool(ann and ann.readOnlyHint)

    # The whole play-loop READ set must carry readOnlyHint so a client that
    # gates every call can auto-allow them.
    for name in (
        "year_plan", "get_state", "get_canonical", "inner_voices",
        "self_knowledge", "how_they_see_me", "recall_memory", "get_postmortem",
        "habituation_status", "list_clocks", "god_view", "server_info",
    ):
        assert is_read_only(name), f"{name} should be annotated read-only"

    # The mutating verbs must NOT be read-only (they legitimately prompt).
    for name in (
        "start_new_life", "play_planned_year", "continue_as_heir",
    ):
        assert not is_read_only(name), f"{name} must not be read-only"



def test_retired_tool_names_unavailable_even_to_legacy_clients():
    tools = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert mcp_server._RETIRED_TOOLS.isdisjoint(tools)
    assert {"year_plan", "play_planned_year"} <= tools


def test_revision_bound_year_plan(sandbox: Path):
    from aetherweave.persistence import load_world, save_world
    minted = mcp_server.start_new_life(seed=42)
    life_id = minted["life_id"]
    world = load_world(life_id)
    world.schema_version = 1
    world.autoplay_enabled = True
    save_world(world, life_id=life_id)
    path = sandbox / "lives" / f"{life_id}.json"
    before = path.read_bytes()
    plan = mcp_server.year_plan(life_id)
    assert "migration_notice" in plan
    mcp_server.get_state(life_id)
    mcp_server.get_canonical(life_id)
    assert path.read_bytes() == before
    params = {"life_id": life_id, "revision": plan["revision"], "plan_id": plan["choices"][0]["id"]}
    with pytest.raises(ValueError, match="confirmation"):
        mcp_server.play_planned_year(**params)
    with pytest.raises(ValueError, match="Stale"):
        mcp_server.play_planned_year(**{**params, "revision": "0" * 64}, confirmed=True)
    with pytest.raises(ValueError, match="offered"):
        mcp_server.play_planned_year(**{**params, "plan_id": "free prose"}, confirmed=True)
    assert path.read_bytes() == before
    committed = mcp_server.play_planned_year(**params, confirmed=True)
    assert committed["world_year"] == minted["year"] + 1
    assert load_world(life_id).schema_version == 2
    assert not load_world(life_id).autoplay_enabled
    new = path.read_bytes()
    with pytest.raises(ValueError, match="Stale"):
        mcp_server.play_planned_year(**params, confirmed=True)
    assert path.read_bytes() == new



def test_successor_is_revision_bound_and_preserves_deceased_life(sandbox: Path):
    from aetherweave.persistence import save_world, load_world
    world = _make_dead_parent_world_with_child()
    path = save_world(world, life_id="heir_source")
    before = path.read_bytes()
    offered = mcp_server.eligible_children("heir_source")
    assert offered["can_continue"]
    params = {"life_id": "heir_source", "revision": offered["revision"], "child_id": "child_a"}
    with pytest.raises(ValueError, match="confirmation"):
        mcp_server.continue_as_heir(**params)
    with pytest.raises(ValueError, match="Stale"):
        mcp_server.continue_as_heir(**{**params, "revision": "0" * 64}, confirmed=True)
    with pytest.raises(ValueError, match="not an eligible"):
        mcp_server.continue_as_heir(**{**params, "child_id": "parent"}, confirmed=True)
    assert path.read_bytes() == before
    result = mcp_server.continue_as_heir(**params, confirmed=True)
    assert path.read_bytes() == before
    heir = load_world(result["life_id"])
    assert heir.protagonist_id == "child_a" and heir.schema_version == 2
    assert not heir.autoplay_enabled
    with pytest.raises(ValueError, match="already committed"):
        mcp_server.continue_as_heir(**params, confirmed=True)
    assert path.read_bytes() == before


def test_real_stdio_wire_confirmation_and_stale_refusal(tmp_path: Path):
    import sys
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def exercise():
        sandbox_home = str(tmp_path)
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "aetherweave.mcp_server"],
            env={"PYTHONPATH": str(Path(mcp_server.__file__).resolve().parents[1]),
                 "HOME": sandbox_home, "XDG_DATA_HOME": sandbox_home,
                 "USERPROFILE": sandbox_home, "APPDATA": sandbox_home,
                 "LOCALAPPDATA": sandbox_home, "AETHERWEAVE_LLM": "none",
                 "PYTHONDONTWRITEBYTECODE": "1"},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}
                assert names.isdisjoint(mcp_server._RETIRED_TOOLS)
                minted = await session.call_tool("start_new_life", {"seed": 4242})
                assert not minted.isError
                life = minted.structuredContent
                offered = await session.call_tool("year_plan", {"life_id": life["life_id"]})
                assert not offered.isError
                plan = offered.structuredContent
                args = {"life_id": life["life_id"], "revision": plan["revision"],
                        "plan_id": plan["choices"][0]["id"]}
                assert (await session.call_tool("play_planned_year", args)).isError
                assert (await session.call_tool("play_planned_year", {**args, "confirmed": "true"})).isError
                confirmed = {**args, "confirmed": True}
                committed = await session.call_tool("play_planned_year", confirmed)
                assert not committed.isError
                assert committed.structuredContent["world_year"] == life["year"] + 1
                assert (await session.call_tool("play_planned_year", confirmed)).isError

    asyncio.run(exercise())
