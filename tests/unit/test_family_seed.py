"""Seeded social circle + graph-derived support."""
from __future__ import annotations

from aetherweave.simulation import Director, create_initial_world
from aetherweave.simulation.engine import _protagonist_support


def test_initial_world_has_seeded_family_and_friends():
    ws = create_initial_world(seed=1729)

    non_prot = [c for c in ws.characters.values() if not c.is_protagonist]
    assert len(non_prot) >= 4, f"expected >=4 non-protagonist characters, got {len(non_prot)}"

    # 2 directions per relation, so >=4 edges => >=2 distinct people connected.
    assert len(ws.graph.edges) >= 4

    # Every edge must touch the protagonist on at least one side.
    pid = ws.protagonist_id
    for (a, b), _ in ws.graph.edges.items():
        assert a == pid or b == pid


def test_first_year_support_from_graph_is_meaningful():
    ws = create_initial_world(seed=1729)
    support = _protagonist_support(ws)
    assert support > 0.3, f"seeded social circle should yield support > 0.3, got {support}"
    assert support <= 1.0


def test_engine_runs_a_year_with_seeded_world():
    ws = create_initial_world(seed=1729)
    director = Director(ws)
    res = director.run_year()
    assert res.year == 2000
    # Graph survives the tick and protagonist still has salient ties.
    salient = [r for r in ws.graph.edges.values() if r.salience > 1.0]
    assert len(salient) >= 4
