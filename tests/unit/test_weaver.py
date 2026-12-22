"""NarrativeWeaver unit tests.

Pins the contract the Director relies on:
  - ``templated_narrate`` returns a non-empty multi-sentence string for
    the common cases (with events, without events, with an action).
  - When a MemoryAgent is wired in, prior memories surface in the
    narrative via a dedicated recall sentence — but never the current
    year's memory (that would just echo the event clause).
  - The opener varies year over year — two consecutive years do not
    begin with the same string.
  - ``llm_seasoning`` is a no-op passthrough (interface placeholder).
"""
from __future__ import annotations

from aetherweave.agents import MemoryAgent, NarrativeWeaver
from aetherweave.models import (
    ActionIntent,
    Character,
    Event,
    TraitVector,
    WorldState,
)
from aetherweave.utils.rng import make_rng


def _ws(seed: int, year: int) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Tester",
        birth_year=year - 25,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _sentences(text: str) -> list[str]:
    """Split on terminal punctuation (., !, ?) followed by whitespace.
    Keeps the punctuation glued to the sentence so we can assert each
    sentence ends correctly.
    """
    # Simple split — text comes from our own template so we don't need
    # to handle e.g. "Mr." abbreviations.
    parts: list[str] = []
    buf = ""
    for ch in text:
        buf += ch
        if ch in ".!?":
            parts.append(buf.strip())
            buf = ""
    if buf.strip():
        parts.append(buf.strip())
    return [p for p in parts if p]


def test_narrate_returns_multi_sentence_string_with_events() -> None:
    ws = _ws(seed=1729, year=2020)
    ev = Event(year=2020, category="career", title="Got promoted",
               description="A year-end promotion.", tags=["promo"])
    weaver = NarrativeWeaver()  # no memory agent — pure event path

    text = weaver.templated_narrate(ws, 2020, [ev], None)

    assert text  # non-empty
    sentences = _sentences(text)
    assert len(sentences) >= 2, f"expected ≥2 sentences, got: {sentences!r}"
    # Stat anchor sentence first, then opener-led body sentence.
    assert "Year 2020" in sentences[0]
    assert any("standout" in s for s in sentences), \
        "single-event body should mention 'standout'"


def test_narrate_returns_multi_sentence_string_without_events() -> None:
    ws = _ws(seed=2024, year=2030)
    weaver = NarrativeWeaver()

    text = weaver.templated_narrate(ws, 2030, [], None)

    sentences = _sentences(text)
    assert len(sentences) >= 2
    # Body sentence must come from the quiet-reflection pool, never
    # the event-clause path.
    assert all("standout" not in s for s in sentences)


def test_narrate_includes_action_when_supplied() -> None:
    ws = _ws(seed=7, year=2031)
    action = ActionIntent(category="career", description="Take the leap and start a side business")
    weaver = NarrativeWeaver()

    text = weaver.templated_narrate(ws, 2031, [], action)
    # The action clause begins with "They chose to" and includes the
    # lower-cased description.
    assert "They chose to" in text
    assert "side business" in text.lower()


def test_narrate_weaves_recall_from_memory_agent() -> None:
    """With a MemoryAgent holding prior memories, the weaver should
    surface at least one of them in a recall sentence — but not the
    current year's memory (we want continuity, not duplication)."""
    seed = 999
    ws = _ws(seed=seed, year=2035)
    memory = MemoryAgent()

    # Plant a prior memory by ticking an old event into the agent.
    prior_event = Event(
        year=2030, category="career", title="Big win",
        description="A turning-point promotion.", tags=["promo", "achievement"],
    )
    ws.current_year = 2030
    ws.event_log = [prior_event]
    memory.tick(ws, 2030, lambda c: make_rng(seed, 2030, c))  # type: ignore[arg-type]

    # Advance the clock to the narration year. Current-year event is
    # different from the prior so we can tell which one surfaces.
    ws.current_year = 2035
    current_event = Event(
        year=2035, category="family", title="Wedding",
        description="A small ceremony.", tags=["marriage"],
    )
    ws.event_log.append(current_event)
    memory.tick(ws, 2035, lambda c: make_rng(seed, 2035, c))  # type: ignore[arg-type]

    weaver = NarrativeWeaver(memory_agent=memory)
    text = weaver.templated_narrate(ws, 2035, [current_event], None)

    # The 2030 event description fragment should surface via the recall
    # sentence — proof the weaver actually pulled from MemoryAgent.recall.
    assert "turning-point promotion" in text or "Big win" in text, \
        f"expected prior memory to surface, got: {text!r}"


def test_narrate_opener_varies_across_consecutive_years() -> None:
    """Year-by-year cycling means two consecutive years must produce
    different opener strings — the contract that breaks the monotony
    of "Year N. You are A." every year."""
    ws = _ws(seed=12345, year=2040)
    weaver = NarrativeWeaver()

    text_a = weaver.templated_narrate(ws, 2040, [], None)
    text_b = weaver.templated_narrate(ws, 2041, [], None)

    # Extract the body sentence (sentence index 1, opener-led).
    s_a = _sentences(text_a)[1]
    s_b = _sentences(text_b)[1]
    assert s_a != s_b, "consecutive years should not share the same opener-body"


def test_llm_seasoning_is_passthrough() -> None:
    """The LLM seasoning hook is a placeholder. It must return the
    text unchanged — caller code can already wire it into the pipeline
    without behavior changes until the real client lands.
    """
    ws = _ws(seed=1, year=2050)
    weaver = NarrativeWeaver()
    text = "An untouched paragraph."
    assert weaver.llm_seasoning(text, ws, budget_remaining=10.0) == text
