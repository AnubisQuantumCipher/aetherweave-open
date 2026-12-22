"""Phase 1 determinism guarantees on the core WorldState fields.

Same seed → identical final core. Different seed → divergent vitality.
We build the world directly here (rather than calling run_years) so we can
inspect the final WorldState; the engine path is the same.
"""
from __future__ import annotations

from aetherweave.simulation import Director, create_initial_world


def _simulate(seed: int, years: int):
    ws = create_initial_world(seed)
    director = Director(ws)
    for _ in range(years):
        res = director.run_year()
        if res.death_occurred:
            break
    return ws


def test_run_years_same_seed_identical_core():
    a = _simulate(seed=999, years=20)
    b = _simulate(seed=999, years=20)
    pa = a.protagonist()
    pb = b.protagonist()
    assert a.current_year == b.current_year
    assert pa.health.vitality == pb.health.vitality
    assert len(a.event_log) == len(b.event_log)
    assert pa.career.human_capital == pb.career.human_capital


def test_run_years_different_seed_diverges():
    a = _simulate(seed=999, years=20)
    b = _simulate(seed=1000, years=20)
    assert a.protagonist().health.vitality != b.protagonist().health.vitality
