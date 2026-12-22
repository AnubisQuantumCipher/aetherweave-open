"""Provider-selection + embedding-client contracts.

Pins:
  * Default ``get_client()`` (no ``AETHERWEAVE_LLM``) returns ``NullLLM``.
  * ``AETHERWEAVE_LLM=grok`` with ``XAI_API_KEY`` set instantiates an
    ``OpenAICompatLLM`` pinned to ``https://api.x.ai/v1``.
  * ``AETHERWEAVE_LLM=grok`` with no key falls back to ``NullLLM`` (warn,
    never raise) — keeps CI green without secrets.
  * ``NullEmbedding.embed`` always returns ``None``.
  * Default ``get_embedding_client()`` (no env) returns ``NullEmbedding``.
  * ``OllamaEmbedding.embed`` returns ``None`` against an unreachable
    localhost port — never raises to the caller.
"""
from __future__ import annotations

import sys
from typing import Any

import pytest

import aetherweave.llm as llm_pkg
from aetherweave.llm import (
    NullEmbedding,
    NullLLM,
    OllamaEmbedding,
    OpenAICompatLLM,
    get_client,
    get_embedding_client,
)


@pytest.fixture(autouse=True)
def _reset_banner_and_cache() -> None:
    """Fresh banner + embedding-client cache for every test.

    The factory caches the embedding client via ``lru_cache``; the
    chat-client factory uses a module-global banner flag. Reset both
    so test ordering can't leak state.
    """
    llm_pkg._BANNER_PRINTED = False
    get_embedding_client.cache_clear()
    yield
    get_embedding_client.cache_clear()


def test_get_client_default_is_null(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AETHERWEAVE_LLM", raising=False)
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    assert isinstance(get_client(), NullLLM)


def test_get_client_grok_with_key_uses_xai_base_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When AETHERWEAVE_LLM=grok and XAI_API_KEY is set, the factory
    must instantiate an OpenAICompatLLM pinned to the xAI base URL.

    We monkeypatch the openai.OpenAI constructor to capture its kwargs
    so we can assert ``base_url='https://api.x.ai/v1'`` without
    actually contacting the network.
    """
    monkeypatch.setenv("AETHERWEAVE_LLM", "grok")
    monkeypatch.setenv("XAI_API_KEY", "test-xai-key")
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    monkeypatch.setenv("AETHERWEAVE_GROK_MODEL", "grok-4")

    captured: dict[str, Any] = {}

    class _FakeOpenAI:
        def __init__(self, *, base_url: str, api_key: str) -> None:
            captured["base_url"] = base_url
            captured["api_key"] = api_key

    # The lazy import inside OpenAICompatLLM.__init__ does
    # ``from openai import OpenAI``; substitute a module that exposes
    # our fake constructor so the real SDK is never touched.
    fake_openai_module = type(sys)("openai")
    fake_openai_module.OpenAI = _FakeOpenAI  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "openai", fake_openai_module)

    client = get_client()
    assert isinstance(client, OpenAICompatLLM)
    assert captured["base_url"] == "https://api.x.ai/v1"
    assert captured["api_key"] == "test-xai-key"


def test_get_client_grok_accepts_grok_api_key_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Operators with muscle memory for ``GROK_API_KEY`` should still
    get a working client when only that variable is set."""
    monkeypatch.setenv("AETHERWEAVE_LLM", "grok")
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setenv("GROK_API_KEY", "fallback-key")

    captured: dict[str, Any] = {}

    class _FakeOpenAI:
        def __init__(self, *, base_url: str, api_key: str) -> None:
            captured["base_url"] = base_url
            captured["api_key"] = api_key

    fake_openai_module = type(sys)("openai")
    fake_openai_module.OpenAI = _FakeOpenAI  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "openai", fake_openai_module)

    client = get_client()
    assert isinstance(client, OpenAICompatLLM)
    assert captured["api_key"] == "fallback-key"


def test_get_client_grok_without_key_falls_back(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AETHERWEAVE_LLM=grok with no keys must NOT raise — fall back to
    NullLLM and warn on stderr so CI stays green without secrets."""
    monkeypatch.setenv("AETHERWEAVE_LLM", "grok")
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("GROK_API_KEY", raising=False)

    client = get_client()
    assert isinstance(client, NullLLM)

    err = capsys.readouterr().err
    assert "Grok unavailable" in err


def test_null_embedding_returns_none() -> None:
    emb = NullEmbedding()
    assert emb.embed("anything") is None
    assert emb.embed("") is None


def test_get_embedding_client_default_is_null(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AETHERWEAVE_EMBEDDING", raising=False)
    assert isinstance(get_embedding_client(), NullEmbedding)


def test_ollama_embedding_unreachable_returns_none() -> None:
    """Against a known-closed port, ``embed`` returns None rather than
    propagating the connection error. Port 64321 is well outside the
    common dev-server range so this is safe in CI."""
    emb = OllamaEmbedding(model="nomic-embed-text", base_url="http://127.0.0.1:64321")
    assert emb.embed("hello world") is None
