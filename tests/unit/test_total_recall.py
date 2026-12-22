"""Tests for Total Recall (F3-lite) — the deliberate deep-past query.

The recall ENGINE (recall_ranked) is covered by the memory tests; these
pin the player-facing contract: recall is deterministic, tag-filtered,
and bounded — so an LLM-played life can reach back across decades and get
real, consistent memories (never a hallucinated past).
"""
from __future__ import annotations

import pytest

from aetherweave.agents.memory import MemoryAgent
from aetherweave.simulation import create_initial_world, default_director


def _lived_world(seed: int, years: int = 60):
    w = create_initial_world(seed=seed)
    d = default_director(w)
    for _ in range(years):
        if d.run_year().death_occurred:
            break
    return w


def test_recall_is_deterministic() -> None:
    w1 = _lived_world(42)
    w2 = _lived_world(42)
    a = MemoryAgent().recall_ranked(w1, query_text="career family loss", max_items=10)
    b = MemoryAgent().recall_ranked(w2, query_text="career family loss", max_items=10)
    assert [(m.year, m.text) for m in a] == [(m.year, m.text) for m in b]


def test_recall_respects_max_items() -> None:
    w = _lived_world(7)
    for n in (1, 3, 8, 20):
        ranked = MemoryAgent().recall_ranked(w, query_text="anything", max_items=n)
        assert len(ranked) <= n


def test_tag_query_filters_to_tagged_memories() -> None:
    w = _lived_world(1)
    # Pick a tag that actually appears in the protagonist's memories.
    all_tags = {t for m in w.protagonist().memories for t in m.tags}
    if not all_tags:
        pytest.skip("no tagged memories")
    tag = sorted(all_tags)[0]
    ranked = MemoryAgent().recall_ranked(w, query_tags=[tag], max_items=15)
    # Tag-queried recall should surface memories carrying that tag near top.
    assert any(tag in m.tags for m in ranked)


def test_recall_handles_empty_query() -> None:
    w = _lived_world(100)
    ranked = MemoryAgent().recall_ranked(w, max_items=5)
    assert len(ranked) <= 5


def test_recall_empty_life_returns_nothing() -> None:
    w = create_initial_world(seed=3)  # year 0, no memories yet
    ranked = MemoryAgent().recall_ranked(w, query_text="x", max_items=5)
    assert ranked == []
