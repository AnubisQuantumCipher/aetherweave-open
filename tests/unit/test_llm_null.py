"""LLM client layer — NullLLM, factory, and lazy-import contract.

Pins:
  * ``NullLLM.chat`` returns a stable stub string (never raises).
  * ``NullLLM.structured`` raises ``NotImplementedError`` — callers
    must defend and fall back to rules.
  * ``get_client()`` with no env returns a ``NullLLM`` (the default
    rules-only path).
  * ``get_client()`` with ``AETHERWEAVE_LLM=ollama`` gracefully falls
    back to ``NullLLM`` when the ``openai`` extra is not installed
    (and prints the banner exactly once).
  * Direct ``OpenAICompatLLM()`` construction without ``openai``
    installed raises a clearly-typed ``LLMUnavailableError`` — never
    a bare ``ImportError``.
  * ``NarrativeWeaver.llm_seasoning`` remains a passthrough when no
    client is wired in (preserves the prior contract for callers).
"""
from __future__ import annotations

import importlib
import sys

import pytest
from pydantic import BaseModel

import aetherweave.llm as llm_pkg
from aetherweave.agents import NarrativeWeaver
from aetherweave.llm import (
    NULL_STUB,
    LLMUnavailableError,
    NullLLM,
    OpenAICompatLLM,
    get_client,
)
from aetherweave.models import Character, TraitVector, WorldState


def _world() -> WorldState:
    prot = Character(id="p", name="Tester", birth_year=1990, is_protagonist=True,
                     traits=TraitVector())
    return WorldState(seed=1, current_year=2025, protagonist_id="p",
                      characters={"p": prot})


@pytest.fixture(autouse=True)
def _reset_banner() -> None:
    """Reset the module-level banner flag so each test sees a clean
    slate (the production code only fires it once per process).

    Autouse so every test in this module gets a fresh banner state —
    matches the contract documented in ``aetherweave.llm.__init__``
    line ~45 and removes the "remember to call _reset_banner()"
    hazard for new tests added later.
    """
    llm_pkg._BANNER_PRINTED = False


def test_null_chat_returns_stub_string() -> None:
    client = NullLLM()
    text = client.chat([{"role": "user", "content": "hi"}])
    assert isinstance(text, str) and text == NULL_STUB


def test_null_structured_raises_not_implemented() -> None:
    class Stub(BaseModel):
        x: int

    client = NullLLM()
    with pytest.raises(NotImplementedError):
        client.structured([{"role": "user", "content": "hi"}], Stub)


def test_get_client_default_is_null(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AETHERWEAVE_LLM", raising=False)
    client = get_client()
    assert isinstance(client, NullLLM)


def test_get_client_ollama_without_openai_falls_back(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """When AETHERWEAVE_LLM=ollama but the openai extra is not
    installed, the factory must NOT raise — it falls back to NullLLM
    and emits a one-time banner on stderr."""
    monkeypatch.setenv("AETHERWEAVE_LLM", "ollama")
    # Force the lazy openai import to fail by inserting a sentinel
    # into sys.modules that raises on attribute access. This simulates
    # "extra not installed" even on developer machines that pip-
    # installed openai locally for experimentation.
    monkeypatch.setitem(sys.modules, "openai", _OpenAIBlocker())

    client = get_client()
    assert isinstance(client, NullLLM)

    err = capsys.readouterr().err
    assert "LLM unavailable" in err
    assert "rules-only narration" in err


def test_openai_compat_construction_without_openai_raises_typed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Direct construction (bypassing the factory) must surface a
    clearly-typed ``LLMUnavailableError`` so callers can distinguish
    "no extra" from a real bug."""
    monkeypatch.setitem(sys.modules, "openai", _OpenAIBlocker())
    monkeypatch.setenv("AETHERWEAVE_LLM_API_KEY", "dummy-key")
    with pytest.raises(LLMUnavailableError):
        OpenAICompatLLM(base_url="http://localhost:11434/v1", model="llama3.2")


def test_narrative_weaver_seasoning_passthrough_without_client() -> None:
    """The legacy passthrough behavior is preserved when no client is
    supplied — guarantees the engine's existing wiring keeps producing
    deterministic text."""
    ws = _world()
    weaver = NarrativeWeaver()
    text = "An untouched paragraph."
    assert weaver.llm_seasoning(text, ws, budget_remaining=10.0) == text


def test_narrative_weaver_seasoning_appends_when_client_provided() -> None:
    """When a real client returns flavor text, the weaver appends it
    with terminal punctuation. The reverse — empty / stub returns —
    must leave the original untouched."""
    ws = _world()
    weaver = NarrativeWeaver()

    flavor_client = _StaticClient(reply="A single quiet observation lingered")
    out = weaver.llm_seasoning("Year 2025.", ws, budget_remaining=10.0,
                               client=flavor_client)
    assert out.startswith("Year 2025.")
    assert out.endswith(".")
    assert "lingered" in out

    # Stub reply -> original returned unchanged.
    stub_client = _StaticClient(reply=NULL_STUB)
    out2 = weaver.llm_seasoning("Year 2025.", ws, budget_remaining=10.0,
                                client=stub_client)
    assert out2 == "Year 2025."

    # Exception in chat -> original returned unchanged (flavor only).
    raising_client = _RaisingClient()
    out3 = weaver.llm_seasoning("Year 2025.", ws, budget_remaining=10.0,
                                client=raising_client)
    assert out3 == "Year 2025."

    # Zero budget -> never even calls the client.
    out4 = weaver.llm_seasoning("Year 2025.", ws, budget_remaining=0.0,
                                client=flavor_client)
    assert out4 == "Year 2025."


def test_llm_package_reimports_cleanly() -> None:
    """Smoke check that the package re-exports its public surface and
    a fresh import doesn't depend on env state."""
    importlib.reload(llm_pkg)
    assert hasattr(llm_pkg, "get_client")
    assert hasattr(llm_pkg, "NullLLM")
    assert hasattr(llm_pkg, "OpenAICompatLLM")
    assert hasattr(llm_pkg, "LLMUnavailableError")


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


class _OpenAIBlocker:
    """sys.modules stand-in that pretends openai is missing — any
    attribute access raises ImportError so the lazy import in
    OpenAICompatLLM.__init__ fails the way it would on a clean machine.
    """

    def __getattr__(self, _name: str) -> object:  # pragma: no cover - trivial
        raise ImportError("simulated: openai not installed")


class _StaticClient:
    """Bare LLMClient stand-in that returns a fixed reply for chat."""

    def __init__(self, *, reply: str) -> None:
        self._reply = reply

    def chat(self, messages, *, max_tokens=256, temperature=0.7, timeout=30.0):  # noqa: ARG002
        return self._reply

    def structured(self, messages, schema_model, **kw):  # noqa: ARG002
        raise NotImplementedError


class _RaisingClient:
    """LLMClient stand-in whose chat raises — exercises the
    weaver's exception swallow."""

    def chat(self, messages, *, max_tokens=256, temperature=0.7, timeout=30.0):  # noqa: ARG002
        raise RuntimeError("boom")

    def structured(self, messages, schema_model, **kw):  # noqa: ARG002
        raise NotImplementedError
