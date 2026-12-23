"""Exact read/paused archive preservation across local SQLite migration."""
import importlib
import json
import sqlite3

import pytest
from pathlib import Path

from aetherweave.simulation.engine import default_director


def test_real_legacy_sqlite_initialization_read_and_first_corrected_year(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "integrations/chatgpt"))
    module = importlib.import_module("continuity")
    prior = json.loads((root / "integrations/sites/native/tests/legacy-v0.7.0-checkpoint.json").read_text())
    cp = json.loads(prior["checkpoint"])
    path = tmp_path / "disposable.sqlite"
    with sqlite3.connect(path) as db:
        for table, key in (("aetherweave_alpha_v1", "active"), ("aetherweave_paused_v1", "paused")):
            db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
            if cp[key] is not None:
                db.execute(f"INSERT INTO {table} VALUES (1,?)", (cp[key],))
    def raw():
        with sqlite3.connect(path) as db:
            return tuple(db.execute(f"SELECT data FROM {table} WHERE id=1").fetchone()[0]
                         for table in ("aetherweave_alpha_v1", "aetherweave_paused_v1"))
    before = raw()
    store = module.SessionStore(str(path))
    with store.session() as session:
        history = session.world.event_log.copy()
        year, revision = session.world.current_year, session.revision
        assert session.world.schema_version == 1
    assert raw() == before
    # Low-level SQL sessions can no longer invent a revision, even around
    # a real Director result. The public decision path must issue the permit.
    with pytest.raises(ValueError, match="Unapproved session mutation"):
        with store.session(write=True) as session:
            staged = session.world.model_copy(deep=True)
            staged.schema_version = 2
            result = default_director(staged).run_year()
            session.world, session.revision, session.story = staged, revision+1, result.narrative
    assert raw() == before
    decisions = importlib.import_module("decisions")
    with store.session(write=True) as session:
        decisions.execute(session, "play_one_year", {"revision": revision, "choice_id": "drift"})
    assert raw()[1] == before[1]
    with store.session() as session:
        assert session.world.schema_version == 2
        assert session.world.current_year == year+1 and session.revision == revision+1
        assert session.world.event_log[:len(history)] == history
