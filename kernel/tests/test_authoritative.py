"""Run against a disposable staged Linux tree, from a separate working directory."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import hashlib
import json
import os
import sys
import subprocess

root = Path(sys.argv[1]).resolve()
if not __debug__:
    raise RuntimeError("Run with assertions enabled")
sys.path[:0] = [str(root / name) for name in
                ("src", "integrations/chatgpt", "integrations/sites/native/source")]
os.environ.pop("AETHERWEAVE_ALPHA_DB", None)
from aetherweave import authority, _authority_profile as adapter
assert authority.PROFILE == "linux-m1-v1" and Path(adapter.__file__).is_relative_to(root)
from aetherweave.persistence import store
from aetherweave import mcp_server as mcp
from aetherweave.simulation.engine import default_director, create_initial_world, TurnAbortedError
from aetherweave.ui.app import AetherWeaveApp
from aetherweave.cli import main
from continuity import SessionStore
from decisions import execute
import engine_case
import server


@contextmanager
def rejects(*errors):
    try:
        yield
    except errors:
        return
    raise AssertionError("write unexpectedly accepted")


@contextmanager
def aborted():
    app.director = default_director(app.world)
    try:
        yield
    except TurnAbortedError as err:
        assert isinstance(err.__cause__, RuntimeError)
        return
    raise AssertionError("a fault must abort the turn")


with TemporaryDirectory() as tmp:
    base = Path(tmp)
    store.get_data_dir = lambda: base
    assert main(["new", "--seed", "789"]) == 0
    life = mcp.start_new_life(seed=1729)["life_id"]
    path = base / "lives" / (life + ".json")
    plan = mcp.year_plan(life)
    args = (life, plan["revision"], plan["choices"][0]["id"])
    before = path.read_bytes()
    with rejects(ValueError):
        mcp.play_planned_year(*args)
    with rejects(ValueError):
        mcp.play_planned_year(*args[:2], "not-offered", confirmed=True)
    assert path.read_bytes() == before
    assert mcp.play_planned_year(*args, confirmed=True)["world_year"] == 2001
    first = path.read_bytes()
    with rejects(ValueError):
        mcp.play_planned_year(*args, confirmed=True)
    assert path.read_bytes() == first
    app = AetherWeaveApp(seed=1729, life_id=life)
    app.world = store.load_world(life)
    app.director = default_director(app.world)
    for _ in range(3):
        app._run_confirmed_year()
    app._safe_autosave(context="quit")
    assert not app._last_save_error and store.load_world(life).current_year == 2004
    print("PASS CLI, local MCP plan, confirmation and replay, three TUI turns and autosave")
    fresh = store.load_world(life)
    fresh.current_year += 1
    with rejects(store.SaveError):
        store.save_world(fresh, life)
    fresh = store.load_world(life)
    fresh.protagonist().name = "forged"
    with rejects(store.SaveError):
        store.save_world(fresh, life)
    historic = create_initial_world(46, ruleset_version=1)
    historic.protagonist().finances.liquid_savings = 12.345
    historic_path = base / "lives" / "historic.json"
    original = historic.model_dump_json(exclude={"schema_version"}).encode()
    historic_path.write_bytes(original)
    loaded = store.load_world("historic")
    store.save_world(loaded, "historic")
    assert historic_path.read_bytes() == original and loaded.schema_version == 1
    assert loaded.protagonist().finances.liquid_savings == 12.345
    print("PASS direct edit refused and untouched v1 bytes with fractional cents preserved")

    sqlite = SessionStore(str(base / "synthetic.db"))
    with sqlite.session(write=True) as s:
        execute(s, "start_life", {"seed": 3})
    with rejects(ValueError), sqlite.session(write=True) as s:
        s.revision += 1
    with rejects(ValueError), sqlite.session(write=True) as s:
        execute(s, "new_life", {"seed": 2, "revision": 1})
        s.story = "unapproved"
    with sqlite.session() as s:
        assert s.revision == 1 and s.world.seed == 3 and not s.paused
    assert server.start_life(seed=42)["revision"] == 1
    with rejects(ValueError), server._session(write=True) as s:
        s.world.current_year += 1
    assert server.show_life_card()["year"] == 2000
    print("PASS memory and SQLite reject tampering before and after authorization")

    before = path.read_bytes()
    orig = app.world.model_dump_json()
    fake = base / "absent"
    with patch.object(adapter, "_EXE", fake):
        for broken in ["missing", "different bytes"]:
            if broken != "missing":
                fake.write_bytes(b"invalid")
            with aborted():
                app._run_confirmed_year()
            assert app.world.model_dump_json() == orig
            with rejects(RuntimeError):
                server.play_one_year(revision=1, choice_id="drift")
            assert server.show_life_card()["revision"] == 1
            with rejects(store.SaveError):
                store.save_world(store.load_world(life), life)
            with rejects(RuntimeError):
                engine_case.apply(dict(job_id="x", base_revision=0, action="start_life",
                    args={"seed": 2}, checkpoint=None, checkpoint_sha256=None), report_refusal=True)
    for code, out, err in [(1, b"DENY\n", b""), (0, b"M0 2001 0\nextra", b""),
                          (0, b"M0 9999 0\n", b""), (0, b"M0 2005 0\n", b"x")]:
        with patch.object(adapter.subprocess,"run",return_value=subprocess.CompletedProcess(
                [],code,out,err)), aborted():
            app._run_confirmed_year()
    with patch.object(adapter.subprocess,"run",side_effect=subprocess.TimeoutExpired([],3)), aborted():
        app._run_confirmed_year()
    assert app.world.model_dump_json() == orig and path.read_bytes() == before
    print("PASS missing, wrong digest, denial, malformed, disagreement, stderr and timeout fail closed")
    assert authority.collect(10, 144010, 0, 1) == (144010, 4, 7, 4)
    rows = engine_case.cases()
    actual = []
    previous = None
    for i, row in enumerate(rows):
        card = dict(row["card"])
        summary = card.pop("year_summary", None)
        active = json.loads(json.loads(engine_case.unpack(row["checkpoint"]))["active"])
        world = active["world"]
        if i not in (0, 8, 11):
            assert summary is not None and previous is not None
            assert summary["revision"] == card["revision"]
            assert summary["protagonist_id"] == world["protagonist_id"]
            assert summary["from_year"] == previous["current_year"]
            assert summary["to_year"] == world["current_year"] == summary["from_year"] + 1
            first = len(previous["event_log"])
            events = world["event_log"]
            assert summary["event_count"] == len(events) - first
            stop = min(len(events), first + 12)
            assert [e["event_index"] for e in summary["events"]] == list(range(first, stop))
            for receipt in summary["events"]:
                event = events[receipt["event_index"]]
                assert (event["year"], event["title"][:120], event["origin"][:120],
                        event["description"][:240]) == (
                    receipt["event_year"], receipt["title"], receipt["origin"], receipt["description"])
        else:
            assert summary is None
        previous = world
        actual.append({"card": card, "checkpoint_sha256": hashlib.sha256(
            row["checkpoint"].encode()).hexdigest()})
    # Keep every prior card field and exact checkpoint digest pinned.
    assert actual == json.loads((root / "integrations/sites/native/tests/reference.json").read_text())
    print("PASS native collection and exact card/checkpoint digest parity for", len(rows), "reference decisions")
