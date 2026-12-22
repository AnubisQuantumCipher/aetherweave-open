"""Phase 1 social-graph deepening: multigraph dimensions + Dunbar layers."""
from __future__ import annotations

import math

from aetherweave.models.relationships import (
    Relationship,
    RelationshipGraph,
    apply_decay_without_interaction,
    count_dunbar_layers,
)


def test_old_shape_relationship_still_constructs():
    rel = Relationship(
        from_id="a",
        to_id="b",
        affection=30.0,
        trust=55.0,
        conflict=5.0,
        last_interact_year=2020,
        salience=2.5,
    )
    assert rel.romance == 0.0
    assert rel.respect == 0.0
    assert rel.affection == 30.0
    assert rel.trust == 55.0


def test_decay_reduces_all_four_dimensions_monotonically():
    rel = Relationship(
        from_id="a",
        to_id="b",
        affection=80.0,
        trust=70.0,
        romance=40.0,
        respect=50.0,
        last_interact_year=2000,
        salience=5.0,
    )
    prev = rel
    last_dims = (prev.affection, prev.trust, prev.romance, prev.respect, prev.salience)
    for year in range(2002, 2015):
        nxt = apply_decay_without_interaction(prev, year, lambda_per_year=0.05)
        dims = (nxt.affection, nxt.trust, nxt.romance, nxt.respect, nxt.salience)
        # every dimension must be strictly smaller (still positive) than the prior step
        for d, p in zip(dims, last_dims, strict=True):
            assert d < p
            assert d > 0.0
        prev = nxt
        last_dims = dims


def test_decay_zero_idle_years_is_noop():
    rel = Relationship(
        from_id="a",
        to_id="b",
        affection=25.0,
        trust=60.0,
        romance=10.0,
        respect=15.0,
        last_interact_year=2025,
        salience=3.0,
    )
    # Same year as last_interact_year => idle 0 after grace.
    same_year = apply_decay_without_interaction(rel, 2025, lambda_per_year=0.05)
    assert same_year.affection == rel.affection
    assert same_year.trust == rel.trust
    assert same_year.romance == rel.romance
    assert same_year.respect == rel.respect
    assert same_year.salience == rel.salience

    # One year later still inside the one-year grace window.
    plus_one = apply_decay_without_interaction(rel, 2026, lambda_per_year=0.05)
    assert plus_one.affection == rel.affection
    assert plus_one.trust == rel.trust
    assert plus_one.romance == rel.romance
    assert plus_one.respect == rel.respect
    assert plus_one.salience == rel.salience


def test_decay_returns_new_object_and_preserves_ids():
    rel = Relationship(
        from_id="a",
        to_id="b",
        affection=50.0,
        last_interact_year=2000,
    )
    out = apply_decay_without_interaction(rel, 2010, lambda_per_year=0.1)
    assert out is not rel
    assert out.from_id == "a"
    assert out.to_id == "b"
    # idle = 10 - 0 - 1 = 9 years, factor = exp(-0.9)
    expected = 50.0 * math.exp(-0.9)
    assert math.isclose(out.affection, expected, rel_tol=1e-9)


def test_count_dunbar_layers_on_200_npc_graph():
    graph = RelationshipGraph()
    # Build 200 outgoing edges from "prot" with descending salience so ordering is deterministic.
    for i in range(200):
        graph.upsert(
            Relationship(
                from_id="prot",
                to_id=f"npc_{i:03d}",
                affection=float(i % 50),
                respect=float((i * 3) % 40),
                salience=10.0 - (i * 0.04),  # 10.0 down to ~2.04
                last_interact_year=2024,
            )
        )
    layers = count_dunbar_layers(graph, "prot")
    assert layers["support_clique"] == 5
    assert layers["sympathy_group"] == 10  # 15 - 5
    assert layers["active_network"] == 35  # 50 - 15
    assert layers["wider_acquaintances"] == 100  # 150 - 50
    # Layers sum to 150 — the outer Dunbar cap — even though graph has 200 edges.
    assert sum(layers.values()) == 150


def test_count_dunbar_layers_handles_sparse_graph():
    graph = RelationshipGraph()
    for i in range(3):
        graph.upsert(
            Relationship(
                from_id="prot",
                to_id=f"npc_{i}",
                salience=1.0 + i,
                last_interact_year=2020,
            )
        )
    layers = count_dunbar_layers(graph, "prot")
    assert layers["support_clique"] == 3
    assert layers["sympathy_group"] == 0
    assert layers["active_network"] == 0
    assert layers["wider_acquaintances"] == 0


def test_count_dunbar_layers_ignores_other_protagonists_edges():
    graph = RelationshipGraph()
    for i in range(10):
        graph.upsert(
            Relationship(
                from_id="prot",
                to_id=f"npc_{i}",
                salience=5.0,
                last_interact_year=2024,
            )
        )
    for i in range(30):
        graph.upsert(
            Relationship(
                from_id="other",
                to_id=f"npc_{i}",
                salience=9.0,
                last_interact_year=2024,
            )
        )
    layers = count_dunbar_layers(graph, "prot")
    assert layers["support_clique"] == 5
    assert layers["sympathy_group"] == 5
    assert layers["active_network"] == 0
    assert layers["wider_acquaintances"] == 0
