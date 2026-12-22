"""Property invariants for the signed tombstone (synthesis #7).

  i.   DETERMINISM: same seed → byte-identical tombstone (payload,
       fingerprint, signature).

  ii.  GENUINE VERIFIES: a freshly minted tombstone always verifies valid.

  iii. ANY MUTATION FAILS: flipping any single payload field invalidates
       the tombstone.
"""
from __future__ import annotations

import copy

import pytest

from aetherweave.exporters.tombstone import build_tombstone, verify_tombstone
from aetherweave.simulation import create_initial_world, default_director

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)


def _dead_world(seed: int):
    w = create_initial_world(seed=seed)
    d = default_director(w)
    for _ in range(120):
        r = d.run_year()
        if r.death_occurred:
            break
    return w


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_tombstone_deterministic(seed: int) -> None:
    w1 = _dead_world(seed)
    if w1.protagonist().death_year is None:
        pytest.skip(f"seed={seed}: protagonist survived 120 ticks")
    a = build_tombstone(w1, life_id="L")
    b = build_tombstone(_dead_world(seed), life_id="L")
    assert a == b, f"seed={seed}: tombstone not deterministic"


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_genuine_verifies(seed: int) -> None:
    w = _dead_world(seed)
    if w.protagonist().death_year is None:
        pytest.skip(f"seed={seed}: protagonist survived 120 ticks")
    ts = build_tombstone(w, life_id="L")
    assert verify_tombstone(ts)["valid"] is True


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_any_payload_mutation_fails(seed: int) -> None:
    w = _dead_world(seed)
    if w.protagonist().death_year is None:
        pytest.skip(f"seed={seed}: protagonist survived 120 ticks")
    ts = build_tombstone(w, life_id="L")
    # Flip each top-level scalar payload field and assert it fails.
    for field in ("name", "seed", "birth_year", "death_year", "lifespan_years",
                  "cause", "epitaph", "event_count"):
        tampered = copy.deepcopy(ts)
        original = tampered["payload"].get(field)
        tampered["payload"][field] = (original or 0) if isinstance(original, str) else "MUTATED"
        if tampered["payload"][field] == original:
            tampered["payload"][field] = "MUTATED-2"
        assert verify_tombstone(tampered)["valid"] is False, (
            f"seed={seed}: mutation of {field} not detected"
        )
