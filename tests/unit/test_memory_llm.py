"""MemoryAgent LLM importance + reflection overlay tests.

The agent stays rules-only by default. When an opt-in LLM client is
wired, two paths upgrade:

  1. Importance — _summarise_event asks the model for a 1-10 integer
     score, maps it to [0.35, 3.5], and takes the max of rules and LLM
     salience so the overlay can only RAISE importance.
  2. Reflection — maybe_reflect asks the model for a one-sentence
     summary of the top-3 salient memories instead of concatenating
     them with " | ".

Both paths fall back to the rules result on any failure (exception,
empty reply, NULL_STUB sentinel, unparseable importance).
"""
from __future__ import annotations

from aetherweave.agents import MemoryAgent
from aetherweave.llm import NullLLM
from aetherweave.models import (
    Character,
    Event,
    Memory,
    TraitVector,
    WorldState,
)
from aetherweave.utils.rng import make_rng


# ---------------------------------------------------------------------------
# World / fixture helpers — mirror the patterns used in test_memory.py and
# test_memory_recall_ranked.py so the schemas stay aligned.
# ---------------------------------------------------------------------------


def _world_with_events(seed: int, year: int, events: list[Event]) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=year - 30,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
        event_log=list(events),
    )


def _world_with_memories(seed: int, year: int, memories: list[Memory]) -> WorldState:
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


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _mem(year: int, text: str, *, tags: list[str] | None = None, salience: float = 1.0) -> Memory:
    return Memory(year=year, text=text, valence=0.0, tags=tags or [], salience=salience)


# ---------------------------------------------------------------------------
# Test-only LLM stubs — mirror the _StaticStructuredClient pattern from
# tests/unit/test_nl_parse.py. We only need chat() here; structured()
# stays a no-op so the protocol type-check passes.
# ---------------------------------------------------------------------------


class _StaticChatClient:
    """LLMClient stand-in: chat returns a fixed string."""

    def __init__(self, *, reply: str) -> None:
        self._reply = reply

    def chat(self, messages, *, max_tokens=256, temperature=0.7, timeout=30.0):  # noqa: ARG002
        return self._reply

    def structured(self, messages, schema_model, **kw):  # noqa: ARG002
        raise NotImplementedError


class _RaisingChatClient:
    """LLMClient stand-in whose chat() always raises."""

    def chat(self, messages, *, max_tokens=256, temperature=0.7, timeout=30.0):  # noqa: ARG002
        raise RuntimeError("simulated chat failure")

    def structured(self, messages, schema_model, **kw):  # noqa: ARG002
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Importance: rules-only baseline (no client + NullLLM)
# ---------------------------------------------------------------------------


def test_no_client_keeps_rules_salience_formula() -> None:
    """Default MemoryAgent() must reproduce the historical salience
    formula salience = clamp(_BASE_SALIENCE + |valence|) per memory."""
    year = 2020
    events = [
        Event(year=year, category="career", title="Got promoted",
              description="Year-end promotion.", tags=["promo"]),
    ]
    ws = _world_with_events(seed=1, year=year, events=events)
    agent = MemoryAgent()
    agent.tick(ws, year, _rng_factory(ws, year))

    promo = ws.protagonist().memories[0]
    # "promo" valence = 0.50 → salience = 1.0 + 0.50 = 1.50.
    assert promo.salience == 1.5


def test_nullllm_is_treated_as_no_client_for_importance() -> None:
    """NullLLM.chat returns NULL_STUB; the agent must NOT call out at
    all (NullLLM is filtered in __init__) and salience matches the
    rules-only path."""
    year = 2020
    events = [
        Event(year=year, category="career", title="Got promoted",
              description="Year-end promotion.", tags=["promo"]),
    ]
    ws_rules = _world_with_events(seed=2, year=year, events=events)
    ws_null = _world_with_events(seed=2, year=year, events=events)

    MemoryAgent().tick(ws_rules, year, _rng_factory(ws_rules, year))
    MemoryAgent(llm=NullLLM()).tick(ws_null, year, _rng_factory(ws_null, year))

    assert ws_rules.protagonist().memories[0].salience == ws_null.protagonist().memories[0].salience


# ---------------------------------------------------------------------------
# Importance: LLM overlay path
# ---------------------------------------------------------------------------


def test_llm_importance_score_lifts_salience_onto_scale() -> None:
    """A model rating of 9 maps to (9/10)*3.5 = 3.15 — which exceeds
    the rules-derived 1.5 (1.0 + |0.50| promo valence) so salience must
    be lifted onto the LLM scale."""
    year = 2020
    events = [
        Event(year=year, category="career", title="Got promoted",
              description="Year-end promotion.", tags=["promo"]),
    ]
    ws = _world_with_events(seed=3, year=year, events=events)
    agent = MemoryAgent(llm=_StaticChatClient(reply="Importance: 9"))
    agent.tick(ws, year, _rng_factory(ws, year))

    promo = ws.protagonist().memories[0]
    # (9/10) * 3.5 = 3.15, well above the 1.5 rules baseline.
    assert promo.salience == 3.15


def test_llm_importance_clamps_above_ten() -> None:
    """An overshoot LLM reply ("99") must clamp to 10 → 3.5 (the cap)."""
    year = 2020
    events = [
        Event(year=year, category="career", title="Mild win",
              description="Small bonus.", tags=["pivot"]),
    ]
    ws = _world_with_events(seed=4, year=year, events=events)
    agent = MemoryAgent(llm=_StaticChatClient(reply="99"))
    agent.tick(ws, year, _rng_factory(ws, year))

    assert ws.protagonist().memories[0].salience == 3.5


def test_llm_importance_never_lowers_salience() -> None:
    """The overlay takes max(rules, llm) — a low LLM score must not
    crowd out a high-valence rules baseline."""
    year = 2020
    events = [
        # "trauma" valence = -0.80 → rules salience = 1.0 + 0.80 = 1.8.
        Event(year=year, category="health", title="Bad break",
              description="A hard year.", tags=["trauma"]),
    ]
    ws = _world_with_events(seed=5, year=year, events=events)
    # LLM rates it 1 → scaled = 0.35, well below the 1.8 rules floor.
    agent = MemoryAgent(llm=_StaticChatClient(reply="1"))
    agent.tick(ws, year, _rng_factory(ws, year))

    # Rules floor preserved.
    assert ws.protagonist().memories[0].salience == 1.8


def test_llm_importance_junk_falls_back_to_rules() -> None:
    """A reply with no parseable integer drops the overlay; salience
    matches the rules-only formula."""
    year = 2020
    events = [
        Event(year=year, category="career", title="Got promoted",
              description="Year-end promotion.", tags=["promo"]),
    ]
    ws = _world_with_events(seed=6, year=year, events=events)
    agent = MemoryAgent(llm=_StaticChatClient(reply="totally unparseable junk"))
    agent.tick(ws, year, _rng_factory(ws, year))

    assert ws.protagonist().memories[0].salience == 1.5


def test_llm_importance_raising_client_falls_back_to_rules() -> None:
    """If chat() raises, the agent must not propagate — rules salience
    is what the protagonist memorises."""
    year = 2020
    events = [
        Event(year=year, category="career", title="Got promoted",
              description="Year-end promotion.", tags=["promo"]),
    ]
    ws = _world_with_events(seed=7, year=year, events=events)
    agent = MemoryAgent(llm=_RaisingChatClient())
    agent.tick(ws, year, _rng_factory(ws, year))

    assert ws.protagonist().memories[0].salience == 1.5


def test_llm_importance_empty_reply_falls_back_to_rules() -> None:
    """Empty string from chat() (e.g. budget-exhausted real client)
    drops the overlay."""
    year = 2020
    events = [
        Event(year=year, category="career", title="Got promoted",
              description="Year-end promotion.", tags=["promo"]),
    ]
    ws = _world_with_events(seed=8, year=year, events=events)
    agent = MemoryAgent(llm=_StaticChatClient(reply=""))
    agent.tick(ws, year, _rng_factory(ws, year))

    assert ws.protagonist().memories[0].salience == 1.5


# ---------------------------------------------------------------------------
# Reflection synthesis
# ---------------------------------------------------------------------------


def test_reflection_no_client_uses_concatenation() -> None:
    """Rules-only synthesis is the established "Reflection: a | b | c"
    join of the top-3 salient memories."""
    year = 2030
    memories = [
        _mem(year - 1, "[career] Big promo.", tags=["promo"],     salience=3.5),
        _mem(year - 1, "[health] Diagnosis.", tags=["diagnosis"], salience=3.5),
        _mem(year,     "[family] Loss.",      tags=["loss"],      salience=3.5),
    ]
    ws = _world_with_memories(seed=9, year=year, memories=memories)
    agent = MemoryAgent()

    result = agent.maybe_reflect(ws, year, threshold=10.0)
    assert result is not None
    # All three top sources concatenated with " | ".
    assert " | " in result.text
    assert "[career] Big promo." in result.text


def test_reflection_llm_synthesis_replaces_concatenation() -> None:
    """When an LLM client is wired, the reflection text uses the model
    response (prefixed with "Reflection: ", capped at 200 chars) instead
    of the deterministic pipe-join."""
    year = 2030
    memories = [
        _mem(year - 1, "[career] Big promo.", tags=["promo"],     salience=3.5),
        _mem(year - 1, "[health] Diagnosis.", tags=["diagnosis"], salience=3.5),
        _mem(year,     "[family] Loss.",      tags=["loss"],      salience=3.5),
    ]
    ws = _world_with_memories(seed=10, year=year, memories=memories)
    stub_reply = "A year of triumph shadowed by grief."
    agent = MemoryAgent(llm=_StaticChatClient(reply=stub_reply))

    result = agent.maybe_reflect(ws, year, threshold=10.0)
    assert result is not None
    assert result.text.startswith("Reflection: ")
    # The stub's reply is embedded; the deterministic pipe-join is gone.
    assert stub_reply in result.text
    assert " | " not in result.text


def test_reflection_llm_synthesis_truncated_to_200_chars_of_reply() -> None:
    """Pathologically long replies must be cropped so a single Memory.text
    row stays bounded."""
    year = 2030
    memories = [
        _mem(year - 1, "[career] Big promo.", tags=["promo"],     salience=3.5),
        _mem(year - 1, "[health] Diagnosis.", tags=["diagnosis"], salience=3.5),
        _mem(year,     "[family] Loss.",      tags=["loss"],      salience=3.5),
    ]
    ws = _world_with_memories(seed=11, year=year, memories=memories)
    long_reply = "x" * 500
    agent = MemoryAgent(llm=_StaticChatClient(reply=long_reply))

    result = agent.maybe_reflect(ws, year, threshold=10.0)
    assert result is not None
    # "Reflection: " (12 chars) + at most 200 chars of reply.
    assert len(result.text) <= 12 + 200


def test_reflection_llm_raising_client_falls_back_to_concatenation() -> None:
    """A chat() that raises must not propagate — reflection text must
    still get written via the deterministic concatenation path."""
    year = 2030
    memories = [
        _mem(year - 1, "[career] Big promo.", tags=["promo"],     salience=3.5),
        _mem(year - 1, "[health] Diagnosis.", tags=["diagnosis"], salience=3.5),
        _mem(year,     "[family] Loss.",      tags=["loss"],      salience=3.5),
    ]
    ws = _world_with_memories(seed=12, year=year, memories=memories)
    agent = MemoryAgent(llm=_RaisingChatClient())

    result = agent.maybe_reflect(ws, year, threshold=10.0)
    assert result is not None
    # Concatenation path was taken.
    assert " | " in result.text
    assert "[career] Big promo." in result.text


def test_reflection_llm_empty_reply_falls_back_to_concatenation() -> None:
    """An empty chat reply (e.g. budget exhaustion) must drop the
    overlay; the reflection still appends via the rules path."""
    year = 2030
    memories = [
        _mem(year - 1, "[career] Big promo.", tags=["promo"],     salience=3.5),
        _mem(year - 1, "[health] Diagnosis.", tags=["diagnosis"], salience=3.5),
        _mem(year,     "[family] Loss.",      tags=["loss"],      salience=3.5),
    ]
    ws = _world_with_memories(seed=13, year=year, memories=memories)
    agent = MemoryAgent(llm=_StaticChatClient(reply=""))

    result = agent.maybe_reflect(ws, year, threshold=10.0)
    assert result is not None
    assert " | " in result.text
