"""Successors and refusal at the common Python commit boundary."""
import pytest

from aetherweave import authority as gate
from aetherweave.simulation.engine import commit_staged_world, create_initial_world


@pytest.mark.property
def test_session_successors_and_local_domain():
    assert gate.session("start_life", 0, 0) == (2000, 1)
    assert gate.session("new_life", 5000, 999) == (2000, 1000)
    assert gate.session("resume_life", 2008, 7, 1950) == (1950, 8)
    for op in gate.SAME_YEAR:
        assert gate.session(op, 5000, 999) == (5000, 1000)
    for op in gate.YEAR_ACTIONS:
        assert gate.session(op, 4999, 999) == (5000, 1000)
    for args in [("start_life", 0, 1), ("new_life", 1999, 1000), ("play_one_year", 5000, 42),
                 ("play_one_year", 2001, True), ("resume_life", 1999, 1, 5001),
                 ("choose_legacy", 2005, 2, 1999), ("unknown", 2000, 1)]:
        with pytest.raises(ValueError):
            gate.session(*args)
    assert gate.local(5000, annual=False) == 5000
    for y in [1799, 5000, 5001, False]:
        with pytest.raises(ValueError):
            gate.local(y, annual=True)


@pytest.mark.property
def test_ambient_edges():
    cap = 4_102_444_800
    assert gate.collect(0, 14400, 999999, 0) == (14400, 1000000, 0, 1)
    assert gate.collect(3, 144003, 2, cap - 2) == (144003, 6, cap, 4)
    assert gate.collect(123, 144125, 8, 6) == (144123, 12, 12, 4)
    for args in [(10, 9, 0, 0), (0, 14399, 0, 0), (0, cap, 999997, 0),
                 (0, cap + 1, 0, 0), (True, 14401, 0, 0), (0, 14400, 1, -1)]:
        with pytest.raises(ValueError):
            gate.collect(*args)


@pytest.mark.property
def test_refusal_preserves_original_root():
    original = create_initial_world(19)
    payload = original.model_dump_json()
    for year, op, seed in [(2002, "play_one_year", 19), (2001, "choose_legacy", 19),
                           (2001, "play_one_year", 20), (2000, "unknown", 19),
                           (2000, "continue_as_heir", 19)]:
        staged = original.model_copy(deep=True)
        staged.current_year, staged.seed = year, seed
        with pytest.raises(ValueError):
            commit_staged_world(original, staged, action=op)
        assert original.model_dump_json() == payload
