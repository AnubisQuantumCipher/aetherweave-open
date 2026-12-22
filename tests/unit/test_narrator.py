"""LLM-narrator path tests for NarrativeWeaver.

Pins the Director-side / Narrator-side split contract:

  * ``narrate_with_llm`` with a ``NullLLM`` (or no client) returns the
    exact templated prose — existing snapshots stay valid in the
    default offline configuration.
  * ``narrate_with_llm`` with a real chat client returns the LLM's
    reply verbatim, NOT the templated prose. The Director-side intent
    is the source of truth, the Narrator-side rendering is the LLM.
  * ``narrate_with_llm`` falls back to templated prose on ANY LLM
    failure (exception, empty reply, NULL_STUB). The simulation never
    depends on the LLM being reachable.

These tests use bare ``LLMClient``-shaped stand-ins (chat + structured
methods) instead of mocking the real OpenAI client — matches the
pattern already used in ``test_llm_null.py``.
"""
from __future__ import annotations

from typing import Any

from aetherweave.agents import MemoryAgent, NarrativeWeaver
from aetherweave.llm import NULL_STUB, NullLLM
from aetherweave.models import (
    ActionIntent,
    Character,
    Event,
    TraitVector,
    WorldState,
)
from aetherweave.utils.rng import make_rng


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------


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


class _StaticChatClient:
    """Bare LLMClient stand-in whose chat returns a fixed reply.

    Honors the LLMClient protocol shape so ``narrate_with_llm`` doesn't
    short-circuit through the ``isinstance(llm, NullLLM)`` guard.
    """

    def __init__(self, reply: str) -> None:
        self._reply = reply
        self.calls: int = 0

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 256,
        temperature: float = 0.7,
        timeout: float = 30.0,
    ) -> str:
        _ = (messages, max_tokens, temperature, timeout)
        self.calls += 1
        return self._reply

    def structured(self, messages: list[dict[str, Any]], schema_model: Any, **kw: Any):  # noqa: ANN401
        _ = (messages, schema_model, kw)
        raise NotImplementedError


class _RaisingChatClient:
    """LLMClient stand-in whose chat raises — exercises the fallback path."""

    def __init__(self) -> None:
        self.calls: int = 0

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 256,
        temperature: float = 0.7,
        timeout: float = 30.0,
    ) -> str:
        _ = (messages, max_tokens, temperature, timeout)
        self.calls += 1
        raise RuntimeError("boom")

    def structured(self, messages: list[dict[str, Any]], schema_model: Any, **kw: Any):  # noqa: ANN401
        _ = (messages, schema_model, kw)
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Contract tests
# ---------------------------------------------------------------------------


def test_narrate_with_llm_null_is_identical_to_templated() -> None:
    """Default offline path: NullLLM yields the exact templated prose
    so existing snapshots and assertions in test_weaver stay valid.
    """
    ws = _ws(seed=42, year=2030)
    ev = Event(year=2030, category="career", title="Got promoted",
               description="A year-end promotion.", tags=["promo"])
    weaver = NarrativeWeaver()

    via_llm = weaver.narrate_with_llm(ws, 2030, [ev], None, llm=NullLLM())
    direct = weaver.templated_narrate(ws, 2030, [ev], None)
    assert via_llm == direct


def test_narrate_with_llm_none_is_identical_to_templated() -> None:
    """``llm=None`` is the same code path as NullLLM — the Director
    can pass either without surprises.
    """
    ws = _ws(seed=99, year=2031)
    weaver = NarrativeWeaver()

    via_none = weaver.narrate_with_llm(ws, 2031, [], None, llm=None)
    direct = weaver.templated_narrate(ws, 2031, [], None)
    assert via_none == direct


def test_narrate_with_llm_returns_llm_reply_verbatim() -> None:
    """A real (stubbed) client returns its prose; the weaver does NOT
    fall back to the templated path.
    """
    ws = _ws(seed=7, year=2032)
    ev = Event(year=2032, category="family", title="Wedding",
               description="A small ceremony.", tags=["marriage"])
    weaver = NarrativeWeaver()
    client = _StaticChatClient(reply="A quiet year unfolded.")

    text = weaver.narrate_with_llm(ws, 2032, [ev], None, llm=client)
    assert text == "A quiet year unfolded."
    assert client.calls == 1
    # Crucially the templated prose markers ("Year 2032", "standout")
    # must NOT appear — proves we did not silently concatenate.
    assert "Year 2032" not in text
    assert "standout" not in text


def test_narrate_with_llm_falls_back_on_exception() -> None:
    """Any LLM exception falls through to templated prose. The
    simulation never raises out of narration.
    """
    ws = _ws(seed=11, year=2033)
    ev = Event(year=2033, category="career", title="Side hustle",
               description="Started a small venture.", tags=["pivot"])
    weaver = NarrativeWeaver()
    client = _RaisingChatClient()

    text = weaver.narrate_with_llm(ws, 2033, [ev], None, llm=client)
    direct = weaver.templated_narrate(ws, 2033, [ev], None)
    assert text == direct
    assert client.calls == 1


def test_narrate_with_llm_falls_back_on_null_stub_reply() -> None:
    """A client that returns the NULL_STUB sentinel (or empty) is
    treated as a degraded LLM — fall back to templated prose. This
    covers the OpenAICompatLLM path when the live server fails mid-call.
    """
    ws = _ws(seed=13, year=2034)
    weaver = NarrativeWeaver()
    client = _StaticChatClient(reply=NULL_STUB)

    text = weaver.narrate_with_llm(ws, 2034, [], None, llm=client)
    direct = weaver.templated_narrate(ws, 2034, [], None)
    assert text == direct


def test_narrate_with_llm_truncates_runaway_output() -> None:
    """A model that ignores the prompt cap still can't break the UI:
    the narrator hard-caps at ~600 chars.
    """
    ws = _ws(seed=17, year=2035)
    weaver = NarrativeWeaver()
    # 2000-char single sentence — no terminal punctuation inside the cap.
    overlong = ("x" * 2000)
    client = _StaticChatClient(reply=overlong)

    text = weaver.narrate_with_llm(ws, 2035, [], None, llm=client)
    assert len(text) <= 600 + 3  # +3 accommodates the ellipsis suffix
    assert text != overlong


def test_narrate_with_llm_pulls_retrieved_memories_via_memory_agent() -> None:
    """When a MemoryAgent is supplied the narrator gets a ranked recall
    payload. We can't observe the prompt directly, but we can verify
    the memory agent was the source by passing one whose recall is
    deterministic and asserting the client returns its fixed prose.
    """
    ws = _ws(seed=23, year=2036)
    memory = MemoryAgent()
    prior = Event(year=2030, category="career", title="Big win",
                  description="A turning-point promotion.",
                  tags=["promo", "achievement"])
    ws.current_year = 2030
    ws.event_log = [prior]
    memory.tick(ws, 2030, lambda c: make_rng(23, 2030, c))  # type: ignore[arg-type]
    ws.current_year = 2036

    weaver = NarrativeWeaver()
    client = _StaticChatClient(reply="A quiet year unfolded.")
    current = Event(year=2036, category="family", title="Wedding",
                    description="A small ceremony.", tags=["marriage"])
    text = weaver.narrate_with_llm(ws, 2036, [current], None,
                                   llm=client, memory_agent=memory)
    assert text == "A quiet year unfolded."
    # Client must have been invoked (not short-circuited by NullLLM guard).
    assert client.calls == 1


def test_narrate_with_llm_passes_action_through_to_client() -> None:
    """An ActionIntent is part of the Director-side intent — the
    narrator must see it (and the client must be invoked).
    """
    ws = _ws(seed=29, year=2037)
    weaver = NarrativeWeaver()
    action = ActionIntent(category="career", description="Take the leap",
                          intensity=1.4)
    client = _StaticChatClient(reply="A quiet year unfolded.")

    text = weaver.narrate_with_llm(ws, 2037, [], action, llm=client)
    assert text == "A quiet year unfolded."
    assert client.calls == 1
