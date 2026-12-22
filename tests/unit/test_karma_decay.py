"""Piecewise karma decay regression tests.

The decay schedule is intentionally sticky in the deep band so a serial
criminal stays a serial criminal across decades. These tests drive
``core_rules_tick`` directly (no Director, no agents) so the karma decay
is the only mutator touching ``prot.karma``.
"""
from __future__ import annotations

import random

from aetherweave.simulation import create_initial_world
from aetherweave.simulation.engine import core_rules_tick
from aetherweave.simulation.events import EventCurator
from aetherweave.utils.rng import make_rng


def _step_only_karma(ws, years: int) -> None:
    """Advance ``years`` ticks with no agents, no action, no event impact —
    isolating the karma-decay step from any other karma mutator."""
    curator = EventCurator()
    for _ in range(years):
        year = ws.current_year

        def rng_factory(category: str, *, _year: int = year) -> random.Random:
            return make_rng(ws.seed, _year, category)

        # Skip every owned slice so death/curator/career/etc. cannot
        # disturb karma indirectly through health collapse, etc.
        core_rules_tick(
            ws,
            year,
            action=None,
            curator=curator,
            rng_factory=rng_factory,
            skip_slices={"biology", "career", "social", "curator", "world"},
        )
        ws.current_year = year + 1


def test_deep_karma_decays_slower_than_shallow_karma() -> None:
    """A protagonist starting at -50 should retain more of their karma
    over 20 years than one starting at -5 (proportionally)."""
    deep_ws = create_initial_world(seed=2026)
    deep_ws.protagonist().karma = -50.0
    shallow_ws = create_initial_world(seed=2026)
    shallow_ws.protagonist().karma = -5.0

    _step_only_karma(deep_ws, years=20)
    _step_only_karma(shallow_ws, years=20)

    deep_retention = abs(deep_ws.protagonist().karma) / 50.0
    shallow_retention = abs(shallow_ws.protagonist().karma) / 5.0
    # Deep karma uses 0.985 for the first ~17 ticks then 0.98; shallow
    # karma uses 0.98 the whole time. Deep retention should be strictly
    # greater than shallow retention.
    assert deep_retention > shallow_retention, (
        f"deep retention {deep_retention} should exceed shallow {shallow_retention}"
    )


def test_zero_karma_stays_zero() -> None:
    """Karma at 0.0 is below the 0.01 deadband, so the decay step
    must leave it untouched (no float drift, no clamp surprise)."""
    ws = create_initial_world(seed=2027)
    ws.protagonist().karma = 0.0
    _step_only_karma(ws, years=10)
    assert ws.protagonist().karma == 0.0


def test_deep_negative_karma_stays_below_minus_fifty_over_fifty_years() -> None:
    """Starting at -100 with no positive karma_delta inputs, the
    protagonist must still sit below -50 after 50 years — proof that
    deep karma is sticky enough to survive a full Marie-style life."""
    ws = create_initial_world(seed=2028)
    ws.protagonist().karma = -100.0
    _step_only_karma(ws, years=50)
    final = ws.protagonist().karma
    assert final < -50.0, f"deep karma decayed too fast: ended at {final}"
    # And we never escaped the bottom of the envelope.
    assert final >= -100.0


def test_karma_clamp_inside_envelope() -> None:
    """Across positive and negative extremes the engine's clamp keeps
    karma within [-100, 100]. The Pydantic validator backstops this,
    but the explicit engine clamp is what we're asserting here."""
    for start in (-100.0, -75.0, -10.0, 0.0, 10.0, 75.0, 100.0):
        ws = create_initial_world(seed=2029)
        ws.protagonist().karma = start
        _step_only_karma(ws, years=30)
        k = ws.protagonist().karma
        assert -100.0 <= k <= 100.0, f"karma escaped envelope: started {start}, ended {k}"
