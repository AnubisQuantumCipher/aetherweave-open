"""Optional embedding client layer.

A tiny pluggable surface mirroring the chat-client design:

  * ``NullEmbedding`` is the always-available no-op primary — every
    ``embed`` call returns ``None`` so callers explicitly fall back to
    their non-embedding path (tag overlap, keyword scoring, etc.).
  * ``OllamaEmbedding`` POSTs to a local Ollama ``/api/embeddings``
    endpoint with a short timeout. Network / parse failures return
    ``None`` — never raise.
  * ``OpenAIEmbedding`` lazy-imports the ``openai`` SDK. When the SDK
    is missing or the call fails, ``embed`` returns ``None``.

xAI's Grok API does NOT expose embeddings (as of model ``grok-4``), so
there is no Grok variant here. Callers selecting ``AETHERWEAVE_LLM=grok``
should still get a ``NullEmbedding`` unless they pair it with an
explicit ``AETHERWEAVE_EMBEDDING=ollama`` or ``=openai``.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from functools import lru_cache
from typing import Any, Protocol, runtime_checkable

# Env that selects the embedding backend. Anything else (or unset)
# yields ``NullEmbedding`` — the rules-only / no-embedding path.
ENV_EMBEDDING_BACKEND = "AETHERWEAVE_EMBEDDING"
ENV_EMBEDDING_MODEL = "AETHERWEAVE_EMBEDDING_MODEL"
ENV_EMBEDDING_BASE_URL = "AETHERWEAVE_EMBEDDING_BASE_URL"
ENV_OPENAI_API_KEY = "AETHERWEAVE_LLM_API_KEY"

_DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
_DEFAULT_OLLAMA_MODEL = "nomic-embed-text"
_DEFAULT_OPENAI_MODEL = "text-embedding-3-small"

# Short timeout — embeddings are an enhancement, not a hard dependency.
# If the local server is asleep we want to fail fast and let callers
# proceed with their non-embedding path.
_OLLAMA_TIMEOUT_SECONDS = 5.0


@runtime_checkable
class EmbeddingClient(Protocol):
    """Structural type every embedding implementation must satisfy.

    Returning ``None`` is the canonical "no embedding available" signal;
    callers MUST check for it and fall back to a non-embedding path.
    """

    def embed(self, text: str) -> list[float] | None: ...


class NullEmbedding:
    """Always-available no-op embedding client.

    Every call returns ``None`` so callers' "no embedding available"
    fallback path is exercised on the default install.
    """

    name = "null"

    def embed(self, text: str) -> list[float] | None:
        _ = text
        return None


class OllamaEmbedding:
    """POST to a local Ollama ``/api/embeddings`` endpoint.

    Uses stdlib ``urllib`` to avoid pulling in ``requests``. Any
    failure (connection refused, timeout, malformed JSON, missing
    ``embedding`` field) returns ``None`` — never raises to the caller.
    """

    name = "ollama"

    def __init__(
        self,
        model: str = _DEFAULT_OLLAMA_MODEL,
        base_url: str = _DEFAULT_OLLAMA_BASE_URL,
    ) -> None:
        # Strip trailing slashes once so url joins stay clean.
        self._model = model
        self._base_url = base_url.rstrip("/")

    def embed(self, text: str) -> list[float] | None:
        if not text:
            return None
        payload = json.dumps({"model": self._model, "prompt": text}).encode("utf-8")
        req = urllib.request.Request(
            f"{self._base_url}/api/embeddings",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=_OLLAMA_TIMEOUT_SECONDS) as resp:
                body = resp.read()
        except (urllib.error.URLError, TimeoutError, OSError, ConnectionError):
            return None
        try:
            data = json.loads(body)
        except (ValueError, json.JSONDecodeError):
            return None
        emb = data.get("embedding") if isinstance(data, dict) else None
        if not isinstance(emb, list) or not emb:
            return None
        # Coerce to floats; reject if any element isn't numeric.
        try:
            return [float(x) for x in emb]
        except (TypeError, ValueError):
            return None


class OpenAIEmbedding:
    """OpenAI / OpenAI-compatible embedding client.

    Lazy-imports the ``openai`` SDK so the dep stays optional. Returns
    ``None`` when the SDK is missing or any API call fails.
    """

    name = "openai"

    def __init__(
        self,
        model: str = _DEFAULT_OPENAI_MODEL,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self._model = model
        resolved_key = api_key or os.environ.get(ENV_OPENAI_API_KEY) or os.environ.get("OPENAI_API_KEY")
        self._client: Any = None
        if not resolved_key:
            return
        try:
            from openai import OpenAI  # type: ignore[import-not-found]
        except Exception:
            return
        try:
            kwargs: dict[str, Any] = {"api_key": resolved_key}
            if base_url:
                kwargs["base_url"] = base_url
            self._client = OpenAI(**kwargs)
        except Exception:
            self._client = None

    def embed(self, text: str) -> list[float] | None:
        if not text or self._client is None:
            return None
        try:
            resp = self._client.embeddings.create(model=self._model, input=text)
        except Exception:
            return None
        try:
            return [float(x) for x in resp.data[0].embedding]
        except (AttributeError, IndexError, TypeError, ValueError):
            return None


@lru_cache(maxsize=1)
def get_embedding_client() -> EmbeddingClient:
    """Return an ``EmbeddingClient`` honoring ``AETHERWEAVE_EMBEDDING``.

    Cached so repeat callers (memory recall, narrative weaver, etc.)
    share a single instance per process. Tests that need a fresh
    selection should call ``get_embedding_client.cache_clear()``.
    """
    backend = (os.environ.get(ENV_EMBEDDING_BACKEND) or "").strip().lower()
    if backend == "ollama":
        model = os.environ.get(ENV_EMBEDDING_MODEL) or _DEFAULT_OLLAMA_MODEL
        base_url = os.environ.get(ENV_EMBEDDING_BASE_URL) or _DEFAULT_OLLAMA_BASE_URL
        return OllamaEmbedding(model=model, base_url=base_url)
    if backend == "openai":
        model = os.environ.get(ENV_EMBEDDING_MODEL) or _DEFAULT_OPENAI_MODEL
        return OpenAIEmbedding(model=model)
    return NullEmbedding()


__all__ = [
    "ENV_EMBEDDING_BACKEND",
    "ENV_EMBEDDING_BASE_URL",
    "ENV_EMBEDDING_MODEL",
    "EmbeddingClient",
    "NullEmbedding",
    "OllamaEmbedding",
    "OpenAIEmbedding",
    "get_embedding_client",
]
