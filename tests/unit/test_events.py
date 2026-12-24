"""Phase 1 data-driven event catalog + curator tests."""
from __future__ import annotations

from aetherweave.models import Event
from aetherweave.simulation import Director, create_initial_world
from aetherweave.simulation.events import (
    EventCurator,
    EventTemplate,
    load_event_catalog,
    wealth_proxy,
)
from aetherweave.utils.rng import make_rng


def test_catalog_loads_60():
    catalog = load_event_catalog()
    assert len(catalog) >= 60
    assert all(isinstance(t, EventTemplate) for t in catalog)
    # No duplicates — loader enforces, but assert at the test boundary too.
    assert len({t.id for t in catalog}) == len(catalog)


def test_curator_respects_age_gate():
    curator = EventCurator()
    # Build a tiny world; pin age to 5 and force the gate roll low so we'd
    # otherwise pick. Then assert no template with age_min > 5 ever returns.
    ws = create_initial_world(seed=1234)
    age = 5
    # Drain many independent rngs to confirm no >age_min violation across trials.
    for trial in range(200):
        r = make_rng(ws.seed + trial, ws.current_year, "events")
        picked = curator.pick(ws, age=age, rng=r)
        if picked is None:
            continue
        # Resolve the version-specific rendered title against the full
        # catalog, not the eligible subset. This independently tests the
        # age gate even when corrected rules reframe a template's prose.
        matches = [t for t in curator.catalog() if curator._render(ws, age, t).title == picked.title]
        assert len(matches) == 1
        tpl = matches[0]
        assert tpl.age_min <= age <= tpl.age_max


def test_curator_returns_event_or_none():
    curator = EventCurator()
    ws = create_initial_world(seed=7)
    nones = 0
    events = 0
    for trial in range(100):
        r = make_rng(ws.seed + trial * 13, ws.current_year + trial, "events")
        result = curator.pick(ws, age=25, rng=r)
        if result is None:
            nones += 1
        else:
            assert isinstance(result, Event)
            events += 1
    # Both outcomes should appear over 100 trials; ~30% fire probability.
    assert nones > 0
    assert events > 0


def test_engine_uses_catalog():
    ws = create_initial_world(seed=111)
    director = Director(ws)
    for _ in range(20):
        res = director.run_year()
        if res.death_occurred:
            break
    titles = {ev.title for ev in ws.event_log if not ev.title.startswith("Death by")}
    assert len(titles) >= 2, f"expected >=2 distinct event titles, got {titles}"


def test_trait_gate_rejects_when_below_threshold():
    catalog = load_event_catalog()
    gated = next(
        t
        for t in catalog
        if t.trait_gates and "risk_tolerance_min" in t.trait_gates
    )
    ws = create_initial_world(seed=2025)
    prot = ws.protagonist()
    # Force trait well below the gate threshold.
    prot.traits.risk_tolerance = -1.0
    assert not gated.trait_gates_pass(prot.traits)
    prot.traits.risk_tolerance = 1.0
    if gated.trait_gates_pass(prot.traits) is False:
        # Gate may require additional fields; ensure at least one config passes.
        for f, v in gated.trait_gates.items():
            field = f.rsplit("_", 1)[0]
            setattr(prot.traits, field, v + 0.5)
    assert gated.trait_gates_pass(prot.traits)


# --- Wealth gate (liquid_savings -> wealth_proxy) ----------------------------


def test_wealth_proxy_band():
    # Pure scalar — every $1M = 1 unit, capped at 10.
    assert wealth_proxy(0.0) == 0.0
    assert wealth_proxy(-50_000.0) == 0.0  # debt-dominant floors at zero
    assert wealth_proxy(500_000.0) == 0.5
    assert wealth_proxy(1_000_000.0) == 1.0
    assert wealth_proxy(5_000_000.0) == 5.0
    assert wealth_proxy(10_000_000.0) == 10.0
    assert wealth_proxy(50_000_000.0) == 10.0  # ceiling


def test_wealth_gate_rejects_when_below_floor():
    # PROPERTY: a template with wealth_gate_min = 5.0 must be excluded
    # from the eligible pool when the protagonist's liquid savings
    # produce a proxy below 5.0. With $1M liquid the proxy is 1.0.
    catalog = load_event_catalog()
    forbes = next(
        (t for t in catalog if t.id == "world_featured_in_forbes"),
        None,
    )
    assert forbes is not None, "world_featured_in_forbes missing from catalog"
    assert forbes.wealth_gate_min == 5.0

    curator = EventCurator()
    ws = create_initial_world(seed=314159)
    prot = ws.protagonist()
    prot.finances.liquid_savings = 1_000_000.0  # proxy = 1.0 -> below 5.0
    ws.current_year = ws.protagonist().birth_year + 35  # in age window

    eligible = curator._eligible(ws, age=35)
    titles = {t.id for t in eligible}
    assert "world_featured_in_forbes" not in titles


def test_wealth_gate_admits_when_at_or_above_floor():
    # PROPERTY: at exactly $5M liquid (proxy = 5.0) the gate must
    # admit — the comparison is `proxy < wealth_gate_min`, so equal
    # passes. The template ALSO has trait/age constraints we satisfy.
    curator = EventCurator()
    ws = create_initial_world(seed=271828)
    prot = ws.protagonist()
    prot.finances.liquid_savings = 5_000_000.0  # proxy = 5.0
    ws.current_year = ws.protagonist().birth_year + 40  # in age window

    eligible = curator._eligible(ws, age=40)
    titles = {t.id for t in eligible}
    assert "world_featured_in_forbes" in titles, (
        f"expected forbes in eligible at proxy=5.0, got titles={sorted(titles)}"
    )
