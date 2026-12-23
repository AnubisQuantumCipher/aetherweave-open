import pytest
from aetherweave.simulation.engine import create_initial_world
from aetherweave.simulation.ambient_life import (
    AmbientState, INTERVAL, MAX_CATCHUP, MAX_RECORDS, recap, transition,
)

def test_off_by_default_and_no_catchup():
    w = create_initial_world(42)
    before = w.model_dump_json()
    assert recap(w, None)["moments"] == []
    with pytest.raises(ValueError):
        transition(w, None, "collect", INTERVAL)
    assert w.model_dump_json() == before

def test_opt_in_deterministic_and_no_world_mutation():
    w = create_initial_world(42)
    before = w.model_dump_json()
    s = transition(w, None, "enable", 100)
    t = transition(w, s, "collect", 100 + 2 * INTERVAL)
    assert t == transition(w, s, "collect", 100 + 2 * INTERVAL)
    assert w.model_dump_json() == before
    assert [m.seq for m in t.records] == [1, 2]
    assert t == AmbientState.model_validate_json(t.model_dump_json())
    assert recap(w, t, 1)["moments"][0]["seq"] == 2
    with pytest.raises(ValueError):
        transition(w, t, "collect", 100 + 2 * INTERVAL)

def test_pause_discards_absence_and_cap():
    w = create_initial_world(42)
    s = transition(w, None, "enable", 0)
    t = transition(w, s, "collect", 100 * INTERVAL)
    assert len(t.records) == MAX_CATCHUP
    assert t.skipped == 100 - MAX_CATCHUP
    p = transition(w, t, "pause", 101 * INTERVAL)
    with pytest.raises(ValueError):
        transition(w, p, "collect", 200 * INTERVAL)
    resumed = transition(w, p, "enable", 200 * INTERVAL)
    assert resumed.records == p.records
    with pytest.raises(ValueError):
        transition(w, resumed, "collect", 200 * INTERVAL)

def test_bound_and_stale_year():
    w = create_initial_world(42)
    s = transition(w, None, "enable", 0)
    for i in range(1, 15):
        s = transition(w, s, "collect", i * MAX_CATCHUP * INTERVAL)
    assert len(s.records) == MAX_RECORDS
    assert recap(w, s)["older_moments_omitted"]
    with pytest.raises(ValueError):
        transition(w, s, "collect", 0)
    w.current_year += 1
    assert not recap(w, s)["enabled"]
    with pytest.raises(ValueError):
        transition(w, s, "collect", s.clock + INTERVAL)

def test_no_cross_life_or_dead_actor():
    w = create_initial_world(42)
    s = transition(w, None, "enable", 0)
    other = create_initial_world(43)
    assert other.protagonist_id != w.protagonist_id
    with pytest.raises(ValueError):
        transition(other, s, "collect", INTERVAL)
    w.protagonist().death_year = w.current_year
    with pytest.raises(ValueError):
        transition(w, s, "collect", INTERVAL)

@pytest.mark.parametrize("bad", [True, -1, 2.5, "4", 4_102_444_801])
def test_invalid_clock(bad):
    with pytest.raises(ValueError):
        transition(create_initial_world(42), None, "enable", bad)
