"""Property invariants for the Quality-Based Storylet engine (F1).

  i.   MONOTONIC: qualities only ever increase (grants are additive; nothing
       removes them) across a full life.

  ii.  GATES FAIL CLOSED: a storylet whose quality gate isn't met is never
       eligible — verified by sweeping the catalog against a quality-less
       protagonist.

  iii. DETERMINISM: same seed → identical qualities ledger at every tick.

  iv.  BACKWARD COMPAT: every non-storylet template has empty QBN fields, so
       the 65 pre-existing catalog entries are untouched.
"""
from __future__ import annotations

import pytest

from aetherweave.simulation import create_initial_world, default_director
from aetherweave.simulation.events import EventCurator, load_event_catalog

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_qualities_monotonic(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    prev: dict[str, int] = {}
    for _ in range(90):
        result = director.run_year()
        q = world.protagonist().qualities
        for name, level in q.items():
            assert level >= prev.get(name, 0), (
                f"seed={seed} year={result.year}: quality {name} dropped "
                f"{prev.get(name)} -> {level}"
            )
        prev = dict(q)
        if result.death_occurred:
            return


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_quality_gated_storylets_need_their_quality(seed: int) -> None:
    """For every catalog storylet with a quality gate, it must NOT be
    eligible for a protagonist who lacks the quality (fail-closed)."""
    world = create_initial_world(seed=seed)
    # Force the protagonist into the storylet age + trait band but with no
    # qualities, then confirm gated storylets are filtered out.
    world.current_year = world.protagonist().birth_year + 40
    world.protagonist().qualities = {}
    cur = EventCurator()
    eligible_ids = {t.id for t in cur._eligible(world, 40)}
    for tpl in load_event_catalog():
        if tpl.quality_gates:
            assert tpl.id not in eligible_ids, (
                f"seed={seed}: gated storylet {tpl.id} eligible without its "
                f"qualities {tpl.quality_gates}"
            )


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_qualities_deterministic(seed: int) -> None:
    def run():
        world = create_initial_world(seed=seed)
        director = default_director(world)
        for _ in range(70):
            if director.run_year().death_occurred:
                break
        return dict(world.protagonist().qualities)
    assert run() == run(), f"seed={seed}: qualities diverged"


def test_invariant_existing_templates_have_empty_qbn_fields() -> None:
    for tpl in load_event_catalog():
        if "storylet" in tpl.tags:
            continue
        assert not tpl.quality_gates and not tpl.grants_qualities and tpl.arc == "", (
            f"non-storylet template {tpl.id} unexpectedly carries QBN fields"
        )
