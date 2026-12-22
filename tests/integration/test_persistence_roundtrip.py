"""Persistence round-trip: a freshly seeded world must save AND reload cleanly.

Regression pin for the ``RelationshipGraph.edges`` tuple-key serialization
gap — pydantic v2 emits ``dict[tuple[str, str], Relationship]`` as
``{"a,b": ...}`` but its strict validator refused to parse the string keys
back into tuples without the before-validator we now ship. Without that
validator, ``load_world`` raised ``ValidationError`` on every saved life
that had any seeded relationships (i.e. every life — `create_initial_world`
always seeds at least parents + siblings + friends).
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from aetherweave.models import WorldState
from aetherweave.persistence import load_world, save_world
from aetherweave.simulation.engine import create_initial_world


@pytest.fixture()
def isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect persistence.get_data_dir to tmp_path for the whole test."""
    monkeypatch.setattr(
        "aetherweave.persistence.store.get_data_dir", lambda: tmp_path
    )
    return tmp_path


def test_world_state_round_trip_preserves_relationship_edges(
    isolated_data_dir: Path,
) -> None:
    world = create_initial_world(seed=1729)
    original_edges = set(world.graph.edges.keys())
    assert original_edges, "create_initial_world should seed at least one edge"

    save_world(world, life_id="round_trip_smoke")
    reloaded = load_world("round_trip_smoke")

    assert isinstance(reloaded, WorldState)
    assert set(reloaded.graph.edges.keys()) == original_edges
    # Every edge's tuple shape must survive — not collapsed to a string key
    # that would silently break ``graph.get(a, b)`` lookups in the engine.
    for key in reloaded.graph.edges.keys():
        assert isinstance(key, tuple) and len(key) == 2


def test_relationship_graph_accepts_legacy_comma_keys() -> None:
    """Already-saved lives (pre-fix) use the comma form — they must still load."""
    from aetherweave.models.relationships import RelationshipGraph

    legacy_json = (
        '{"edges":{"alice,bob":{"from_id":"alice","to_id":"bob",'
        '"affection":0.0,"trust":40.0,"conflict":0.0,'
        '"last_interact_year":0,"history":[],"salience":1.0}}}'
    )
    graph = RelationshipGraph.model_validate_json(legacy_json)
    assert list(graph.edges.keys()) == [("alice", "bob")]


def test_relationship_graph_accepts_pipe_keys() -> None:
    """Forward-compat: if a future save format ever emits pipe-joined keys,
    the validator must keep them parseable so we never trap operators
    between two incompatible on-disk shapes."""
    from aetherweave.models.relationships import RelationshipGraph

    pipe_json = (
        '{"edges":{"alice|bob":{"from_id":"alice","to_id":"bob",'
        '"affection":0.0,"trust":40.0,"conflict":0.0,'
        '"last_interact_year":0,"history":[],"salience":1.0}}}'
    )
    graph = RelationshipGraph.model_validate_json(pipe_json)
    assert list(graph.edges.keys()) == [("alice", "bob")]
