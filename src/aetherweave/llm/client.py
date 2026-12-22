"""LLM client layer.

A tiny, pluggable surface that lets the simulation stay 100% offline by
default while leaving a door open for an optional local Ollama or any
OpenAI-compatible HTTP endpoint to provide flavor narration.

Design contract:

  * ``NullLLM`` is the always-available, deterministic, never-fails
    primary. Returns a stub string for ``chat`` and raises
    ``NotImplementedError`` for ``structured`` — callers must defend.
  * ``OpenAICompatLLM`` is the optional path. It lazy-imports
    ``openai`` so the dependency is truly optional; constructing it
    without ``openai`` installed raises ``LLMUnavailableError`` (a
    clearly-typed signal the factory turns into a graceful fallback).
  * Both clients honor a per-life budget (max calls + max tokens). When
    exhausted the client refuses gracefully (returns the fallback or
    raises ``LLMBudgetExhausted`` depending on the call site policy).

This module is import-safe even when ``openai`` is not installed — the
import is deferred until ``OpenAICompatLLM.__init__`` actually runs.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel

# Default Ollama OpenAI-compatible endpoint + a small, broadly-available
# local model. Both can be overridden at construction or via env.
_DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434/v1"
_DEFAULT_OLLAMA_MODEL = "llama3.2"

# Env var names — kept in one place so the README and any future docs
# can reference a single source of truth.
ENV_BASE_URL = "AETHERWEAVE_LLM_BASE_URL"
ENV_MODEL = "AETHERWEAVE_LLM_MODEL"
ENV_API_KEY = "AETHERWEAVE_LLM_API_KEY"

# Grok / xAI configuration. xAI's API is OpenAI-compatible so we route
# through ``OpenAICompatLLM`` with a pinned base URL and the operator's
# xAI key. ``XAI_API_KEY`` is the canonical name; ``GROK_API_KEY`` is
# accepted as a fallback for muscle-memory compatibility.
ENV_XAI_API_KEY = "XAI_API_KEY"
ENV_GROK_API_KEY_FALLBACK = "GROK_API_KEY"
ENV_GROK_MODEL = "AETHERWEAVE_GROK_MODEL"
_GROK_BASE_URL = "https://api.x.ai/v1"
_DEFAULT_GROK_MODEL = "grok-4"

# Sentinel string the Null client always returns so tests / UI can detect
# the "no LLM configured" path explicitly rather than guessing at empty.
NULL_STUB = "(no LLM configured)"


class LLMUnavailableError(RuntimeError):
    """Raised when an optional LLM client cannot be constructed
    (missing extra, unreachable server, etc.). The factory in
    ``aetherweave.llm.__init__`` catches this and falls back to NullLLM.
    """


class LLMBudgetExhausted(RuntimeError):
    """Raised when a per-life budget (calls or tokens) is exhausted and
    the caller asked the client to fail loudly instead of returning a
    fallback string.
    """


@dataclass
class LLMBudget:
    """Per-life budget tracker. Both limits are inclusive — the call
    that pushes us over is the one that gets refused.
    """

    max_calls: int = 50
    max_tokens: int = 8000
    calls_used: int = 0
    tokens_used: int = 0
    # Reserved for future per-category accounting (e.g. "narration" vs
    # "decision"). Today the simulator only seasons narrative text.
    by_category: dict[str, int] = field(default_factory=dict)

    def remaining_calls(self) -> int:
        return max(0, self.max_calls - self.calls_used)

    def remaining_tokens(self) -> int:
        return max(0, self.max_tokens - self.tokens_used)

    def can_spend(self, est_tokens: int = 0) -> bool:
        return (
            self.calls_used < self.max_calls
            and (self.tokens_used + est_tokens) <= self.max_tokens
        )

    def record(self, tokens: int, category: str = "general") -> None:
        self.calls_used += 1
        self.tokens_used += max(0, int(tokens))
        self.by_category[category] = self.by_category.get(category, 0) + 1


@runtime_checkable
class LLMClient(Protocol):
    """Structural type any client implementation must satisfy.

    Methods are kwargs-only past the messages list so callers can
    evolve without breaking signature compatibility.
    """

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 256,
        temperature: float = 0.7,
        timeout: float = 30.0,
    ) -> str: ...

    def structured(
        self,
        messages: list[dict[str, Any]],
        schema_model: type[BaseModel],
        **kw: Any,
    ) -> BaseModel: ...


class NullLLM:
    """Always-available, deterministic, never-fails primary client.

    ``chat`` returns a fixed stub string (the literal ``NULL_STUB``)
    so callers that wire it into a narrative pipeline produce stable
    output and tests can pin behavior.

    ``structured`` raises ``NotImplementedError`` — there's no honest
    way to synthesize a schema-valid model without a real LLM, and the
    factory contract is that callers must catch this and fall back to
    rules-only logic.
    """

    name = "null"

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 256,
        temperature: float = 0.7,
        timeout: float = 30.0,
    ) -> str:
        # Arguments intentionally accepted to match the protocol.
        _ = (messages, max_tokens, temperature, timeout)
        return NULL_STUB

    def structured(
        self,
        messages: list[dict[str, Any]],
        schema_model: type[BaseModel],
        **kw: Any,
    ) -> BaseModel:
        _ = (messages, schema_model, kw)
        raise NotImplementedError(
            "NullLLM cannot synthesize structured output; "
            "callers must defend via try/except and fall back to rules."
        )


class OpenAICompatLLM:
    """OpenAI-compatible HTTP client (Ollama, vLLM, OpenAI proper, etc.).

    Lazy-imports ``openai`` inside ``__init__`` so the dependency stays
    optional. The constructor raises ``LLMUnavailableError`` when the
    extra is not installed or the SDK refuses to initialize — the
    factory turns that into a graceful fallback.
    """

    name = "openai_compat"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        budget: LLMBudget | None = None,
    ) -> None:
        # Resolve config: explicit kwargs > env > Ollama defaults.
        resolved_base = base_url or os.environ.get(ENV_BASE_URL) or _DEFAULT_OLLAMA_BASE_URL
        resolved_model = model or os.environ.get(ENV_MODEL) or _DEFAULT_OLLAMA_MODEL
        # Ollama doesn't require a real key but the openai SDK demands a
        # non-empty string — "ollama" is the conventional placeholder.
        resolved_key = (
            api_key
            or os.environ.get(ENV_API_KEY)
            or ("ollama" if _DEFAULT_OLLAMA_BASE_URL in resolved_base else "")
        )
        if not resolved_key:
            # An explicit OpenAI endpoint without a key cannot succeed.
            raise LLMUnavailableError(
                f"OpenAICompatLLM: no api key (set {ENV_API_KEY} or pass api_key=...)"
            )

        # Lazy import — keeps the dependency optional.
        try:
            from openai import OpenAI  # type: ignore[import-not-found]
        except Exception as exc:  # noqa: BLE001 — surface root cause
            raise LLMUnavailableError(
                "openai package not installed; install with the 'llm' extra: "
                "uv pip install -e '.[llm]'"
            ) from exc

        self._base_url = resolved_base
        self._model = resolved_model
        self._budget = budget or LLMBudget()
        try:
            self._client = OpenAI(base_url=resolved_base, api_key=resolved_key)
        except Exception as exc:  # noqa: BLE001
            raise LLMUnavailableError(f"OpenAI client init failed: {exc}") from exc

    # ----- public API -----

    @property
    def budget(self) -> LLMBudget:
        return self._budget

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 256,
        temperature: float = 0.7,
        timeout: float = 30.0,
    ) -> str:
        if not self._budget.can_spend(max_tokens):
            # Refuse gracefully — callers wire the fallback in. They get
            # the stub string so downstream string ops still work.
            return NULL_STUB
        try:
            resp = self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
            )
        except Exception:
            # Network / server / schema failure — never bubble. The
            # caller's policy is "rules-first, LLM is flavor only".
            return NULL_STUB

        text = _extract_text(resp)
        # Token accounting: prefer reported usage, fall back to estimate.
        used = _estimate_tokens(resp, text, fallback=max_tokens // 2)
        self._budget.record(used, category="chat")
        return text

    def structured(
        self,
        messages: list[dict[str, Any]],
        schema_model: type[BaseModel],
        *,
        max_tokens: int = 512,
        temperature: float = 0.2,
        timeout: float = 30.0,
    ) -> BaseModel:
        if not self._budget.can_spend(max_tokens):
            raise LLMBudgetExhausted(
                f"budget exhausted: calls={self._budget.calls_used}/{self._budget.max_calls}, "
                f"tokens={self._budget.tokens_used}/{self._budget.max_tokens}"
            )

        # Attempt 1: server-side response_format (OpenAI proper / vLLM).
        # The SDK ignores unknown kwargs for older servers, so we try
        # the structured path first and fall back to JSON-extraction.
        schema_json = schema_model.model_json_schema()
        text: str | None = None
        try:
            resp = self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": schema_model.__name__, "schema": schema_json},
                },
            )
            text = _extract_text(resp)
            used = _estimate_tokens(resp, text, fallback=max_tokens // 2)
            self._budget.record(used, category="structured")
        except Exception:
            # Older servers (Ollama early builds, plain llama.cpp) reject
            # the response_format kwarg. Re-prompt with a JSON-only
            # instruction and parse from the raw text.
            text = None

        if text is None:
            # Attempt 2: plain chat + regex JSON extraction. Inject a
            # tail instruction so even small local models try to comply.
            messages_with_hint = list(messages) + [
                {
                    "role": "system",
                    "content": (
                        "Respond with a single JSON object that matches this schema; "
                        "no prose, no markdown:\n" + json.dumps(schema_json)
                    ),
                }
            ]
            try:
                resp = self._client.chat.completions.create(
                    model=self._model,
                    messages=messages_with_hint,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    timeout=timeout,
                )
            except Exception as exc:  # noqa: BLE001
                raise LLMUnavailableError(f"structured chat failed: {exc}") from exc
            text = _extract_text(resp)
            used = _estimate_tokens(resp, text, fallback=max_tokens // 2)
            self._budget.record(used, category="structured")

        payload = _extract_json_object(text)
        if payload is None:
            raise LLMUnavailableError(
                "structured: could not extract JSON object from model response"
            )
        return schema_model.model_validate(payload)


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _extract_text(resp: Any) -> str:
    """Pull the assistant message text out of an OpenAI ChatCompletion."""
    try:
        choice = resp.choices[0]
        msg = choice.message
        content = getattr(msg, "content", None)
        if content is None:
            return ""
        return str(content)
    except Exception:
        return ""


def _estimate_tokens(resp: Any, text: str, *, fallback: int) -> int:
    """Prefer the server-reported total_tokens; fall back to a crude
    char/4 estimate so the budget tracker still moves forward when the
    backend (e.g. Ollama < 0.1.40) omits the ``usage`` field.
    """
    usage = getattr(resp, "usage", None)
    if usage is not None:
        total = getattr(usage, "total_tokens", None)
        if isinstance(total, int) and total > 0:
            return total
    if text:
        return max(1, len(text) // 4)
    return max(1, fallback)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Pull the first balanced JSON object out of a possibly-prosey
    model response. Uses a simple brace-counter — stdlib ``re`` does
    not support recursive patterns, and pulling in the ``regex``
    package would defeat the "no extra dep" goal of this layer.
    """
    if not text:
        return None
    # Fast path: the whole string is valid JSON.
    try:
        loaded = json.loads(text)
        if isinstance(loaded, dict):
            return loaded
    except Exception:
        pass

    # Slow path: scan for the first {...} balanced block.
    depth = 0
    start = -1
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start != -1:
                candidate = text[start : i + 1]
                try:
                    loaded = json.loads(candidate)
                    if isinstance(loaded, dict):
                        return loaded
                except Exception:
                    start = -1
                    continue
    return None


def get_grok_client(model: str | None = None) -> LLMClient:
    """Build a Grok (xAI) client, falling back to NullLLM when no key.

    xAI is OpenAI-compatible so we reuse ``OpenAICompatLLM`` with a
    pinned ``base_url`` and resolve the API key from ``XAI_API_KEY``
    (canonical) or ``GROK_API_KEY`` (fallback). Missing key emits a
    one-line stderr warning and returns ``NullLLM`` — never raises, so
    CI stays green without secrets configured.
    """
    api_key = os.environ.get(ENV_XAI_API_KEY) or os.environ.get(ENV_GROK_API_KEY_FALLBACK)
    if not api_key:
        # Stderr-only: matches the package-level banner channel and
        # keeps stdout clean for save-dump callers.
        import sys
        print(
            f"Grok unavailable: no {ENV_XAI_API_KEY} or {ENV_GROK_API_KEY_FALLBACK} set; "
            f"falling back to NullLLM",
            file=sys.stderr,
        )
        return NullLLM()
    resolved_model = model or os.environ.get(ENV_GROK_MODEL) or _DEFAULT_GROK_MODEL
    try:
        return OpenAICompatLLM(base_url=_GROK_BASE_URL, model=resolved_model, api_key=api_key)
    except LLMUnavailableError:
        # Surface the openai-missing path the same way as the factory
        # in __init__.py — return NullLLM so the simulator keeps
        # running deterministically.
        import sys
        print(
            "Grok client init failed (openai extra missing?); falling back to NullLLM",
            file=sys.stderr,
        )
        return NullLLM()


__all__ = [
    "ENV_API_KEY",
    "ENV_BASE_URL",
    "ENV_GROK_API_KEY_FALLBACK",
    "ENV_GROK_MODEL",
    "ENV_MODEL",
    "ENV_XAI_API_KEY",
    "LLMBudget",
    "LLMBudgetExhausted",
    "LLMClient",
    "LLMUnavailableError",
    "NULL_STUB",
    "NullLLM",
    "OpenAICompatLLM",
    "get_grok_client",
]
