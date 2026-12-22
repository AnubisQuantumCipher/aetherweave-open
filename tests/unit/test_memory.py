"""MemoryAgent unit tests.

Covers the contract the engine + weaver depend on:
  - Ticks append one Memory per current-year protagonist event.
  - The episodic layer mirrors ``prot.memories`` exactly (no shadow store).
  - The short-term window respects the year cutoff.
  - The semantic index groups by tag and is rebuilt after a tick.
  - Recall sorts by salience and respects both the recency window and
    the tag filter (OR semantics across query tags).
  - Re-running the same tick does NOT duplicate the same memory.
"""
from __future__ import annotations

from aetherweave.agents import MemoryAgent
from aetherweave.models import (
    Character,
    Event,
    TraitVector,
    WorldState,
)
from aetherweave.utils.rng import make_rng


def _ws_with_events(seed: int, year: int, events: list[Event]) -> WorldState:
    """Build a minimal world: one protagonist, supplied events already in
    the event log. Mirrors the post-Director state where agents see the
    current tick's events via ``world.event_log``.
    """
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=year - 30,
        is_protagonist=True,
        traits=TraitVector(),
    )
    ws = WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
        event_log=list(events),
    )
    return ws


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def test_tick_appends_one_memory_per_event() -> None:
    year = 2020
    events = [
        Event(year=year, category="career", title="Got promoted",
              description="Year-end promotion.", tags=["promo", "achievement"]),
        Event(year=year, category="family", title="Met someone",
              description="A new partner.", tags=["romance"]),
    ]
    ws = _ws_with_events(seed=1729, year=year, events=events)
    agent = MemoryAgent()

    agent.tick(ws, year, _rng_factory(ws, year))

    prot = ws.protagonist()
    assert len(prot.memories) == 2
    # Each memory was tagged from its source event.
    tags = {tag for m in prot.memories for tag in m.tags}
    assert "promo" in tags
    assert "romance" in tags
    # Positive-valence events drive salience above the 1.0 base.
    assert all(m.salience > 1.0 for m in prot.memories)


def test_tick_dedups_re_entrant_tick() -> None:
    """A second tick over the same world (e.g. testing replay) must not
    double the same memory — the engine's append-only contract relies on
    MemoryAgent being idempotent within a single year."""
    year = 2021
    ev = Event(year=year, category="career", title="Side project",
               description="Small win.", tags=["pivot"])
    ws = _ws_with_events(seed=42, year=year, events=[ev])
    agent = MemoryAgent()

    agent.tick(ws, year, _rng_factory(ws, year))
    agent.tick(ws, year, _rng_factory(ws, year))

    assert len(ws.protagonist().memories) == 1


def test_short_term_window_filters_by_year() -> None:
    """Five-year default window means memories older than (latest - 5)
    must not appear in the short-term layer.
    """
    year = 2025
    events = [
        Event(year=year - 10, category="career", title="Old win",
              description="Long ago.", tags=["achievement"]),
        Event(year=year - 2, category="career", title="Recent win",
              description="Recently.", tags=["promo"]),
        Event(year=year, category="family", title="Today",
              description="Now.", tags=["marriage"]),
    ]
    ws = _ws_with_events(seed=77, year=year, events=events)
    agent = MemoryAgent()

    # Tick each year individually so the year field stamps correctly.
    for ev in events:
        # Stage a fresh single-event log so the agent only writes one row
        # per simulated year (mimics the real Director flow).
        ws.event_log = [ev]
        agent.tick(ws, ev.year, _rng_factory(ws, ev.year))

    short = agent.short_term(ws)
    short_years = {m.year for m in short}
    assert year - 10 not in short_years, "old memory leaked past window"
    assert year - 2 in short_years
    assert year in short_years


def test_recall_returns_recent_items_sorted_by_salience() -> None:
    """Recall returns items inside the recency window, sorted by
    salience desc, capped at max_items."""
    year = 2030
    events = [
        # Old trauma — high |valence|, high salience, but outside window.
        Event(year=year - 25, category="health", title="Trauma A",
              description="Long-ago wound.", tags=["trauma"]),
        # Recent moderate-positive.
        Event(year=year - 3, category="career", title="Promo A",
              description="Recent promo.", tags=["promo"]),
        # Recent high-negative.
        Event(year=year - 1, category="health", title="Loss A",
              description="Loss.", tags=["loss"]),
        # Recent low-key.
        Event(year=year, category="social", title="New tie",
              description="A new connection.", tags=["new_tie"]),
    ]
    ws = _ws_with_events(seed=999, year=year, events=events)
    agent = MemoryAgent()
    for ev in events:
        ws.event_log = [ev]
        agent.tick(ws, ev.year, _rng_factory(ws, ev.year))

    recalled = agent.recall(ws, max_items=8, recency_window=20)
    assert all(m.year >= year - 20 for m in recalled), "recency window violated"
    # Old trauma must have been dropped by the recency window.
    titles = [_strip_prefix(m.text) for m in recalled]
    assert not any(t.startswith("Trauma A") for t in titles)
    # The highest-|valence| recent memory ('loss', |0.65|) ranks first.
    assert recalled[0].text.startswith("[health] Loss A")


def test_recall_tag_filter_is_or_semantics() -> None:
    year = 2040
    events = [
        Event(year=year - 1, category="career", title="Promo",
              description="Up.", tags=["promo", "achievement"]),
        Event(year=year - 1, category="family", title="Wedding",
              description="Tied.", tags=["marriage"]),
        Event(year=year - 1, category="social", title="Met someone",
              description="New face.", tags=["new_tie"]),
    ]
    ws = _ws_with_events(seed=111, year=year, events=events)
    agent = MemoryAgent()
    for ev in events:
        ws.event_log = [ev]
        agent.tick(ws, ev.year, _rng_factory(ws, ev.year))

    # Filter to career-adjacent tags only.
    career_hits = agent.recall(ws, tags={"promo", "achievement"})
    assert len(career_hits) == 1
    assert career_hits[0].text.startswith("[career]")

    # Filter to family OR social tags — OR semantics returns both.
    family_or_social = agent.recall(ws, tags={"marriage", "new_tie"})
    matched_titles = {_strip_prefix(m.text).split(".")[0] for m in family_or_social}
    assert matched_titles == {"Wedding", "Met someone"}

    # Filter that matches nothing → empty list, not an exception.
    assert agent.recall(ws, tags={"nonexistent_tag"}) == []


def test_semantic_index_rebuilds_after_tick() -> None:
    """The semantic dict[tag] → list[Memory] reflects the latest episodic
    state. Two ticks across two years must end up with both years'
    tags in the index.
    """
    ws = _ws_with_events(seed=222, year=2050, events=[
        Event(year=2050, category="career", title="Year A win",
              description="A.", tags=["promo"]),
    ])
    agent = MemoryAgent()
    agent.tick(ws, 2050, _rng_factory(ws, 2050))
    # Read the index, then mutate via another tick — the cache should
    # invalidate and rebuild on next read.
    first = agent.semantic(ws)
    assert "promo" in first

    ws.current_year = 2051
    ws.event_log.append(Event(year=2051, category="family", title="Year B",
                              description="B.", tags=["marriage"]))
    agent.tick(ws, 2051, _rng_factory(ws, 2051))
    second = agent.semantic(ws)
    assert "promo" in second
    assert "marriage" in second


def test_tick_ignores_events_protagonist_not_in() -> None:
    """An event with a non-empty ``involved`` list that excludes the
    protagonist must not generate a memory for them."""
    year = 2060
    ev = Event(year=year, category="social", title="Other people",
               description="Two NPCs talk.",
               involved=["npc_1", "npc_2"], tags=["gossip"])
    ws = _ws_with_events(seed=333, year=year, events=[ev])
    agent = MemoryAgent()

    agent.tick(ws, year, _rng_factory(ws, year))

    assert ws.protagonist().memories == []


def _strip_prefix(text: str) -> str:
    """Strip the '[category] ' prefix the memory agent prepends. Helps
    test assertions read like the source title without re-implementing
    the format.
    """
    if text.startswith("[") and "] " in text:
        return text.split("] ", 1)[1]
    return text
