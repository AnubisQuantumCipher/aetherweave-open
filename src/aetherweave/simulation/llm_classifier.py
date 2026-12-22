"""LLM fallback classifier for free-text authored actions.

The rules-based regex walk in ``action_classifier`` covers the bulk of
authored prose, but the long tail (idioms, conjugations, rare verbs)
slips through and lands in the moderate-decision catch-all — a year
shaped by "a year defined by the choice" with mild karma drift. When
an LLM is wired, we ask it to classify the leftover before falling
through, which lets one-off creative inputs produce shaped severity,
karma, and tags without us having to enumerate every conjugation in
the regex tables.

Contract (mirrors the rest of the LLM layer):

  * ``NullLLM`` or no client: returns ``None``; caller falls back to
    the rules catch-all.
  * Any failure mode (exception, schema mismatch, budget exhaustion,
    server unreachable): returns ``None``. Never raises.
  * On success: every numeric field is hard-clamped after the LLM
    speaks — the LLM cannot author CATASTROPHIC severity, cannot
    exceed the karma band [-30, +20], cannot push impacts beyond the
    safety rails, and is capped at 6 ripple years. The clamps are
    enforced *here*, not on trust. Tags are merged with the
    ``llm_classified`` marker so post-hoc inspection can attribute
    which branch shaped the year.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from aetherweave.llm.client import LLMClient, NullLLM
from aetherweave.models import WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_MAJOR,
    SEVERITY_MINOR,
    SEVERITY_MODERATE,
    ClassifiedAction,
)

# Allowed Event categories — must match models.state.Event.category Literal.
_ALLOWED_CATEGORIES: frozenset[str] = frozenset({
    "career", "family", "social", "health", "chaos", "world", "decision",
})

# Severity tier mapping. We deliberately omit ``catastrophic`` — the LLM
# is never trusted with the line that cannot be uncrossed (murder,
# protagonist death). Catastrophic stays in the regex table.
_SEVERITY_BY_LABEL: dict[str, float] = {
    "minor": SEVERITY_MINOR,
    "moderate": SEVERITY_MODERATE,
    "major": SEVERITY_MAJOR,
}

# Hard clamps applied after the LLM speaks.
_KARMA_LO = -30.0
_KARMA_HI = +20.0
_STRESS_LO = -0.5
_STRESS_HI = +0.5
_MENTAL_LO = -15.0
_MENTAL_HI = +15.0
_VITALITY_LO = -15.0
_VITALITY_HI = +15.0
_RIPPLE_LO = 0
_RIPPLE_HI = 6
_TAG_CAP = 6


class LlmClassification(BaseModel):
    """Structured shape the LLM emits. Pydantic schema feeds the
    structured-output prompt so the model knows the field layout."""

    model_config = ConfigDict(strict=True, extra="forbid")

    category: str
    title: str
    severity_label: str
    karma_delta: float
    tags: list[str] = Field(default_factory=list)
    impacts_stress: float = 0.0
    impacts_mental: float = 0.0
    impacts_vitality: float = 0.0
    ripple_horizon: int = 2


_SYSTEM_PROMPT = (
    "You classify free-text player actions in a life simulator. Return "
    "JSON with the fields shown. category must be one of: career, "
    "family, social, health, chaos, world, decision. severity_label "
    "must be minor/moderate/major. karma_delta is the moral cost: "
    "positive for altruism, negative for harm. Be honest — a brutal "
    "murder is karma_delta -25, a hookup is karma_delta 0, charity is "
    "+5 to +10. Tags are 3-6 short strings."
)


def llm_classify(
    text: str,
    world: WorldState,
    llm: Optional[LLMClient],
) -> Optional[ClassifiedAction]:
    """Ask the LLM to classify ``text`` into a ``ClassifiedAction``.

    Returns ``None`` when no LLM is available or any error path is hit;
    the caller falls back to the regex catch-all. Every numeric field
    in the response is hard-clamped before construction — the LLM is
    treated as untrusted input even when it succeeds.
    """
    _ = world  # reserved for future per-world prompt seasoning
    if llm is None or isinstance(llm, NullLLM):
        return None

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": text or ""},
    ]
    try:
        candidate = llm.structured(messages, LlmClassification)
    except Exception:
        # Any failure (NotImplementedError, network, schema mismatch,
        # budget exhaustion): silently fall through to the catch-all.
        return None
    if not isinstance(candidate, LlmClassification):
        return None

    return _build_classified(text, candidate)


def _build_classified(
    text: str,
    candidate: LlmClassification,
) -> ClassifiedAction:
    """Apply hard clamps and assemble a ``ClassifiedAction``.

    Confidence defaults to 0.7 for any LLM fallback. If the LLM
    returned a non-canonical category we still rescue it to "decision"
    (so the rest of the simulation stays well-typed) but downgrade
    confidence to 0.4 and attach an ambiguity_hint so the MCP surface
    can flag the answer as "I read this as X, magnitude unclear".
    """
    raw_category = candidate.category
    category_in_canonical = raw_category in _ALLOWED_CATEGORIES
    category = raw_category if category_in_canonical else "decision"
    # severity_label outside the allowed tier set (including "catastrophic")
    # gets capped to MAJOR — we never let the LLM author catastrophic.
    severity_label = (candidate.severity_label or "").strip().lower()
    severity = _SEVERITY_BY_LABEL.get(severity_label, SEVERITY_MAJOR)
    karma_delta = _clamp(candidate.karma_delta, _KARMA_LO, _KARMA_HI)
    impacts = {
        "stress_load": _clamp(candidate.impacts_stress, _STRESS_LO, _STRESS_HI),
        "mental_stability": _clamp(candidate.impacts_mental, _MENTAL_LO, _MENTAL_HI),
        "vitality": _clamp(candidate.impacts_vitality, _VITALITY_LO, _VITALITY_HI),
    }
    ripple = max(_RIPPLE_LO, min(_RIPPLE_HI, int(candidate.ripple_horizon)))
    title = (candidate.title or "A choice that shaped the year").strip()[:120]
    # Tag list: dedup, cap at 6 LLM-supplied entries, then prepend the
    # canonical markers so downstream inspection can attribute origin.
    llm_tags: list[str] = []
    for tag in candidate.tags:
        cleaned = str(tag).strip()
        if cleaned and cleaned not in llm_tags:
            llm_tags.append(cleaned)
        if len(llm_tags) >= _TAG_CAP:
            break
    tags = ["llm_classified", "authored", *llm_tags]

    if category_in_canonical:
        confidence = 0.7
        ambiguity_hint: Optional[str] = None
    else:
        # The LLM returned a category we don't recognise — surface that
        # uncertainty rather than swallowing it as a "decision" silently.
        confidence = 0.4
        allowed = ", ".join(sorted(_ALLOWED_CATEGORIES))
        ambiguity_hint = (
            f"I read this as '{raw_category}', magnitude unclear — "
            f"did you mean one of: {allowed}?"
        )

    return ClassifiedAction(
        description=text,
        category=category,
        title=title,
        tags=tags,
        severity=severity,
        karma_delta=karma_delta,
        impacts=impacts,
        mutations=[],
        ripple_horizon=ripple,
        confidence=confidence,
        ambiguity_hint=ambiguity_hint,
    )


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(value)))


__all__ = ["LlmClassification", "llm_classify"]
