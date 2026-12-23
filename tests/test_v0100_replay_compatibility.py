"""Historical baseline and uninterrupted/restarted v2 qualification.

The fixture was captured from the exact released v0.10.0 source, never
regenerated from the candidate under test. Both raw serialized world and
narrative hashes must match at every historical annual checkpoint.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from aetherweave.models import WorldState
from aetherweave.simulation.actions import derive_options
from aetherweave.simulation.engine import create_initial_world, default_director

# CPython 3.12 changed float summation; independently capture the released
# engine under each supported interpreter rather than comparing its raw
# JSON bytes across different arithmetic implementations.
FIXTURE = "v0100_legacy_replay_py311.json" if sys.version_info[:2] == (3, 11) else "v0100_legacy_replay.json"
BASELINE = json.loads((Path(__file__).parent / "fixtures" / FIXTURE).read_text())


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def action(world, categories, index):
    category = categories[index % len(categories)]
    if category == "drift":
        return None
    return next((opt for opt in derive_options(world, world.current_year - world.protagonist().birth_year)
                 if opt.category == category and opt.description != "custom"), None)


@pytest.mark.parametrize("case", BASELINE["cases"], ids=lambda case: str(case["seed"]))
def test_v1_matches_exact_published_replay(case):
    world = create_initial_world(case["seed"], ruleset_version=1)
    actual = [[digest(world.model_dump_json()), None]]
    assert actual[0] == case["hashes"][0], (case["seed"], "genesis")
    for index in range(case["limit"]):
        if world.protagonist().death_year is not None:
            break
        result = default_director(world).run_year(action(world, case["actions"], index))
        actual.append([digest(world.model_dump_json()), digest(result.narrative)])
        assert actual[-1] == case["hashes"][index + 1], (case["seed"], index)
    assert actual == case["hashes"]


@pytest.mark.parametrize("seed,categories,max_years", [
    (5, ["family"], 90), (42, ["family", "health", "career", "social", "drift"], 90),
    (100, ["family", "career", "health"], 90), (2, ["risk", "family", "career", "drift"], 90),
])
def test_v2_complete_result_and_world_restart_equivalence(seed, categories, max_years):
    retained = create_initial_world(seed, ruleset_version=2)
    rebuilt = WorldState.model_validate_json(retained.model_dump_json())
    director = default_director(retained)
    for index in range(max_years):
        if retained.protagonist().death_year is not None:
            break
        selected = action(retained, categories, index)
        result = director.run_year(selected)
        restart_result = default_director(rebuilt).run_year(selected)
        assert result.model_dump() == restart_result.model_dump(), (seed, index)
        assert retained.model_dump_json() == rebuilt.model_dump_json(), (seed, index)
        rebuilt = WorldState.model_validate_json(rebuilt.model_dump_json())
    if seed == 5:
        marriages = [e for e in retained.event_log if e.title == "Married"]
        births = [e for e in retained.event_log if e.title == "Child born"]
        assert retained.protagonist().death_year is not None and marriages and births
        for marriage in marriages:
            spouse_id = next(i for i in marriage.involved if i != retained.protagonist_id)
            spouse = retained.characters[spouse_id]
            assert spouse.values_alignment["marriage_year"] == marriage.year
            assert "npc_partner_hash" not in spouse.values_alignment


def test_historical_money_mode_is_explicit_and_not_serialized(tmp_path, monkeypatch):
    explicit = create_initial_world(42, ruleset_version=1)
    assert explicit._historical_money_replay
    assert not explicit._historical_replay_advanced
    default_director(explicit).run_year(None)
    assert explicit._historical_replay_advanced
    assert explicit.protagonist().finances.money_cents is None
    from aetherweave.persistence import store
    monkeypatch.setattr(store, "get_data_dir", lambda: tmp_path)
    with pytest.raises(store.SaveError, match="Historical library replay"):
        store.save_world(explicit, "historical")
    assert not (tmp_path / "lives" / "historical.json").exists()
    payload = explicit.model_dump_json()
    assert "_historical_money_replay" not in payload
    loaded = WorldState.model_validate_json(payload)
    assert not loaded._historical_money_replay
    default_director(loaded).run_year(None)
    assert loaded.protagonist().finances.money_cents is not None
    # A new normal world never inherits the context flag.
    normal = create_initial_world(42, ruleset_version=2)
    default_director(normal).run_year(None)
    assert normal.protagonist().finances.money_cents is not None
