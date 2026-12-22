"""Tests for MemoryAgent.recall_ranked and maybe_reflect.

Stanford generative-agents retrieval is recency × importance × relevance,
each min-max normalised then linearly combined. We exercise the three
axes independently by tuning the weights, plus the reflection trigger
that synthesises a new "reflection"-tagged memory when accumulated
salience in the recent window crosses the threshold.
"""
from __future__ import annotations

from aetherweave.agents import MemoryAgent
from aetherweave.models import (
    Character,
    Memory,
    TraitVector,
    WorldState,
)


def _world(seed: int, year: int, memories: list[Memory]) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=year - 30,
        is_protagonist=True,
        traits=TraitVector(),
        memories=list(memories),
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _mem(year: int, text: str, *, tags: list[str] | None = None, salience: float = 1.0) -> Memory:
    return Memory(year=year, text=text, valence=0.0, tags=tags or [], salience=salience)


def test_recall_ranked_combines_three_axes() -> None:
    year = 2030
    memories = [
        _mem(year - 20, "[health] Old trauma. Long ago.", tags=["trauma"], salience=3.5),
        _mem(year - 5,  "[career] Promotion. Mid career.", tags=["promo"], salience=2.0),
        _mem(year - 1,  "[social] Coffee with friend.",   tags=["new_tie"], salience=1.1),
    ]
    ws = _world(seed=1, year=year, memories=memories)
    agent = MemoryAgent()

    ranked = agent.recall_ranked(ws, max_items=8)
    assert len(ranked) == 3
    texts = [m.text for m in ranked]
    # With equal weights and no query, the mid memory loses on every
    # axis (not the most recent, not the most salient, no relevance) so
    # it must rank LAST overall.
    assert texts[-1] == "[career] Promotion. Mid career."
    # The remaining two tie at combined score 1.0 (one wins recency, one
    # wins importance, relevance is zero). Year-desc tie-break promotes
    # the recent one.
    assert texts[0] == "[social] Coffee with friend."


def test_recency_weight_pulls_recent_memory_to_top() -> None:
    year = 2030
    memories = [
        _mem(year - 25, "Ancient highly salient win.",  tags=["achievement"], salience=3.5),
        _mem(year - 1,  "Last year's mild moment.",     tags=["mild"],        salience=1.0),
    ]
    ws = _world(seed=2, year=year, memories=memories)
    agent = MemoryAgent()

    # Crank recency, zero out the other axes.
    ranked = agent.recall_ranked(
        ws, max_items=2, w_recency=1.0, w_importance=0.0, w_relevance=0.0,
    )
    assert ranked[0].text == "Last year's mild moment."

    # Crank importance instead — the ancient highly salient memory wins.
    ranked = agent.recall_ranked(
        ws, max_items=2, w_recency=0.0, w_importance=1.0, w_relevance=0.0,
    )
    assert ranked[0].text == "Ancient highly salient win."


def test_relevance_weight_brings_tag_matches_first() -> None:
    year = 2030
    memories = [
        _mem(year - 1, "Recent unrelated event.", tags=["mild"],   salience=1.0),
        _mem(year - 8, "Older career memory.",    tags=["career"], salience=1.5),
        _mem(year - 9, "Older family memory.",    tags=["family"], salience=1.5),
    ]
    ws = _world(seed=3, year=year, memories=memories)
    agent = MemoryAgent()

    # With high relevance weight + a career query, the career memory
    # should outrank the more-recent unrelated one.
    ranked = agent.recall_ranked(
        ws,
        query_tags={"career"},
        w_recency=0.5,
        w_importance=0.0,
        w_relevance=2.0,
    )
    assert ranked[0].text == "Older career memory."


def test_relevance_query_text_token_overlap() -> None:
    year = 2030
    memories = [
        _mem(year - 1, "Recent unrelated event.",     salience=1.0),
        _mem(year - 5, "Saved a dog from a fire.",    salience=1.5),
        _mem(year - 6, "Lost a tooth at the dentist.", salience=1.5),
    ]
    ws = _world(seed=4, year=year, memories=memories)
    agent = MemoryAgent()

    ranked = agent.recall_ranked(
        ws,
        query_text="dog fire",
        w_recency=0.0,
        w_importance=0.0,
        w_relevance=1.0,
    )
    assert ranked[0].text.startswith("Saved a dog from a fire")


def test_recall_ranked_caps_to_max_items() -> None:
    year = 2030
    memories = [_mem(year - i, f"event {i}.", salience=1.0) for i in range(20)]
    ws = _world(seed=5, year=year, memories=memories)
    agent = MemoryAgent()

    ranked = agent.recall_ranked(ws, max_items=3)
    assert len(ranked) == 3


def test_recall_ranked_empty_memory_returns_empty() -> None:
    year = 2030
    ws = _world(seed=6, year=year, memories=[])
    agent = MemoryAgent()
    assert agent.recall_ranked(ws) == []


def test_maybe_reflect_appends_when_threshold_crossed() -> None:
    year = 2030
    # Three salient memories sum to 9.0 — below threshold. Add a fourth
    # to push the window total to 12.0.
    memories = [
        _mem(year - 2, "[career] Big promo. Major win.",   tags=["promo"],     salience=3.0),
        _mem(year - 1, "[health] Heart scare. Diagnosis.", tags=["diagnosis"], salience=3.0),
        _mem(year - 1, "[family] Wedding day. Joy.",       tags=["marriage"],  salience=3.0),
        _mem(year,     "[health] Bereavement. Loss.",      tags=["loss"],      salience=3.0),
    ]
    ws = _world(seed=7, year=year, memories=memories)
    agent = MemoryAgent()

    result = agent.maybe_reflect(ws, year, threshold=10.0)
    assert result is not None
    assert result.tags == ["reflection"]
    assert result.text.startswith("Reflection: ")
    # The synthesised memory was appended to the protagonist's log.
    last = ws.protagonist().memories[-1]
    assert last is result


def test_maybe_reflect_below_threshold_is_noop() -> None:
    year = 2030
    memories = [
        _mem(year - 1, "Mild thing.", salience=1.0),
        _mem(year,     "Another mild thing.", salience=1.0),
    ]
    ws = _world(seed=8, year=year, memories=memories)
    agent = MemoryAgent()

    before = len(ws.protagonist().memories)
    result = agent.maybe_reflect(ws, year, threshold=10.0)
    assert result is None
    assert len(ws.protagonist().memories) == before


def test_maybe_reflect_is_idempotent_within_year() -> None:
    year = 2030
    memories = [
        _mem(year - 1, "[career] Big promo.", tags=["promo"],     salience=3.5),
        _mem(year - 1, "[health] Diagnosis.", tags=["diagnosis"], salience=3.5),
        _mem(year,     "[family] Loss.",      tags=["loss"],      salience=3.5),
    ]
    ws = _world(seed=9, year=year, memories=memories)
    agent = MemoryAgent()

    first = agent.maybe_reflect(ws, year, threshold=10.0)
    second = agent.maybe_reflect(ws, year, threshold=10.0)
    assert first is not None
    # Second call must NOT append another reflection for the same year.
    assert second is None
    reflections = [m for m in ws.protagonist().memories if "reflection" in m.tags]
    assert len(reflections) == 1


def test_maybe_reflect_synthesis_uses_top_three_salient() -> None:
    year = 2030
    memories = [
        _mem(year - 1, "low.",    salience=1.0),
        _mem(year - 1, "MID.",    salience=2.0),
        _mem(year,     "HIGH-A.", salience=3.5),
        _mem(year,     "HIGH-B.", salience=3.5),
        _mem(year,     "HIGH-C.", salience=3.5),
    ]
    ws = _world(seed=10, year=year, memories=memories)
    agent = MemoryAgent()

    result = agent.maybe_reflect(ws, year, threshold=10.0)
    assert result is not None
    # Top three sources by salience: HIGH-A, HIGH-B, HIGH-C — the LOW
    # row must not appear in the synthesised text.
    assert "low." not in result.text
    assert "HIGH-A." in result.text
    assert "HIGH-B." in result.text
    assert "HIGH-C." in result.text


def test_maybe_reflect_excludes_prior_reflections_from_synthesis() -> None:
    """A reflection must never recurse into its own predecessors —
    that path doubles text length per cycle and OOMs the process.
    """
    base_year = 2020
    memories: list[Memory] = []
    agent = MemoryAgent()
    max_len_seen = 0
    for offset in range(40):
        year = base_year + offset
        # Three high-salience ordinary memories per year so the threshold trips.
        memories.append(_mem(year, f"ordinary-A-{year}.", salience=3.5))
        memories.append(_mem(year, f"ordinary-B-{year}.", salience=3.5))
        memories.append(_mem(year, f"ordinary-C-{year}.", salience=3.5))
        ws = _world(seed=11, year=year, memories=memories)
        ws.protagonist().memories = memories
        agent.maybe_reflect(ws, year, threshold=10.0)
        last_reflection = next(
            (m for m in reversed(memories) if "reflection" in m.tags),
            None,
        )
        if last_reflection is not None:
            max_len_seen = max(max_len_seen, len(last_reflection.text))

    # The fix bounds reflection text by the three source-memory lengths
    # (roughly "Reflection: ordinary-A-YYYY. | ordinary-B-YYYY. |
    # ordinary-C-YYYY.") — well under 200 chars. Pre-fix this grows
    # unbounded.
    assert max_len_seen < 400, (
        f"reflection text length {max_len_seen} suggests recursion regression"
    )


def test_maybe_reflect_returns_none_when_window_is_all_reflections() -> None:
    """If the window contains only reflection-tagged memories, the
    synthesis source is empty — we must NOT pick a reflection back into
    a new reflection. Returning None is the right answer.
    """
    year = 2030
    memories = [
        _mem(year - 1, "Reflection: x | y | z.", tags=["reflection"], salience=2.5),
        _mem(year,     "Reflection: a | b | c.", tags=["reflection"], salience=2.5),
        _mem(year,     "Reflection: m | n | o.", tags=["reflection"], salience=2.5),
        _mem(year,     "Reflection: p | q | r.", tags=["reflection"], salience=2.5),
        _mem(year,     "Reflection: s | t | u.", tags=["reflection"], salience=2.5),
    ]
    ws = _world(seed=12, year=year + 1, memories=memories)
    agent = MemoryAgent()
    result = agent.maybe_reflect(ws, year + 1, threshold=5.0)
    assert result is None
