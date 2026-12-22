"""LLM client layer (lazy, pluggable: Null primary, OpenAI-compat optional).

Public entry point is :func:`get_client`. The factory is conservative
on purpose:

  * Default: ``NullLLM`` (always works, no network, no deps).
  * If ``AETHERWEAVE_LLM`` is set to ``ollama`` or ``openai`` (case-
    insensitive), the factory attempts to construct an
    ``OpenAICompatLLM`` with env-driven config; any failure (missing
    extra, server unreachable, bad key) falls back to NullLLM and
    prints a one-time banner so the operator knows narration is
    rules-only.

The factory's signature accepts either a ``WorldState`` (for future
per-life budget plumbing) or a plain config dict — both are optional
and ignored today. Keeping the door open avoids touching callers when
budget-from-world plumbing lands.
"""
from __future__ import annotations

import os
import sys
from typing import Any

from .client import (
    ENV_API_KEY,
    ENV_BASE_URL,
    ENV_GROK_API_KEY_FALLBACK,
    ENV_GROK_MODEL,
    ENV_MODEL,
    ENV_XAI_API_KEY,
    LLMBudget,
    LLMBudgetExhausted,
    LLMClient,
    LLMUnavailableError,
    NULL_STUB,
    NullLLM,
    OpenAICompatLLM,
    get_grok_client,
)
from .embeddings import (
    ENV_EMBEDDING_BACKEND,
    EmbeddingClient,
    NullEmbedding,
    OllamaEmbedding,
    OpenAIEmbedding,
    get_embedding_client,
)
from .intent import ALLOWED_CATEGORIES, parse_intent
from .prompts import get_narrator_system_prompt

# Env var that selects the backend. Anything other than the recognized
# values (or unset) yields NullLLM. ``grok`` is routed through the
# dedicated ``get_grok_client`` factory which handles the xAI base URL
# and key-fallback rules.
ENV_BACKEND = "AETHERWEAVE_LLM"
_RECOGNIZED = frozenset({"ollama", "openai", "openai-compat", "openai_compat", "grok"})

# Module-level so the banner only fires once per process. The unit
# tests reset this via a fixture if they need to re-exercise the path.
_BANNER_PRINTED = False


def _print_banner_once(reason: str) -> None:
    global _BANNER_PRINTED
    if _BANNER_PRINTED:
        return
    _BANNER_PRINTED = True
    # Banner goes to stderr so it doesn't pollute simulator stdout when
    # the CLI is piping save dumps. Plain ASCII per project convention.
    print(
        f"LLM unavailable, using rules-only narration ({reason})",
        file=sys.stderr,
    )


def get_client(world_or_config: Any = None) -> LLMClient:
    """Return an LLMClient honoring ``AETHERWEAVE_LLM`` env selection.

    Always returns a valid client — never raises. When the optional
    path fails (no openai extra, no server, bad config) we fall back
    to ``NullLLM`` and emit a one-time banner.

    ``world_or_config`` is accepted for forward compatibility (per-life
    budgets, per-world overrides) but is ignored today.
    """
    _ = world_or_config

    backend = (os.environ.get(ENV_BACKEND) or "").strip().lower()
    if backend not in _RECOGNIZED:
        return NullLLM()

    if backend == "grok":
        # ``get_grok_client`` already does the warn-and-fallback dance
        # and returns ``NullLLM`` when no key is set, so we never raise.
        return get_grok_client()

    try:
        return OpenAICompatLLM()
    except LLMUnavailableError as exc:
        _print_banner_once(str(exc))
        return NullLLM()
    except Exception as exc:  # noqa: BLE001 — never let the factory raise
        _print_banner_once(f"unexpected {type(exc).__name__}: {exc}")
        return NullLLM()


__all__ = [
    "ALLOWED_CATEGORIES",
    "ENV_API_KEY",
    "ENV_BACKEND",
    "ENV_BASE_URL",
    "ENV_EMBEDDING_BACKEND",
    "ENV_GROK_API_KEY_FALLBACK",
    "ENV_GROK_MODEL",
    "ENV_MODEL",
    "ENV_XAI_API_KEY",
    "EmbeddingClient",
    "LLMBudget",
    "LLMBudgetExhausted",
    "LLMClient",
    "LLMUnavailableError",
    "NULL_STUB",
    "NullEmbedding",
    "NullLLM",
    "OllamaEmbedding",
    "OpenAICompatLLM",
    "OpenAIEmbedding",
    "get_client",
    "get_embedding_client",
    "get_grok_client",
    "get_narrator_system_prompt",
    "parse_intent",
]
