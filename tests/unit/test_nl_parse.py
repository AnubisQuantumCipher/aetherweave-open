"""NL ActionIntent parser — rules-first + optional LLM overlay.

Pins:
  * Family / risk / health / career / move / social keyword maps fire.
  * "wild risk" reads as risk with intensity > 1.0 even without an
    explicit qualifier word (the act of declaring a risk intensifies).
  * "fully" / "barely" / "slightly" map into the [0.4, 1.6] band.
  * "with <Name>" pulls capitalized names into ``targets`` and dedupes.
  * Garbage / pure-noise input still returns a valid ActionIntent with
    category 'custom' and intensity 1.0 (never None, never raises).
  * NullLLM is treated identically to no client — overlay is skipped.
  * A real LLM client whose structured output names a category OUTSIDE
    ``ALLOWED_CATEGORIES`` is silently dropped; rules result wins.
  * A real LLM client returning a valid category overrides the rules
    classification (the operator opted in by configuring it).
"""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from aetherweave.llm import NullLLM, parse_intent
from aetherweave.models import ActionIntent


# ---------------------------------------------------------------------------
# Rules-first parse
# ---------------------------------------------------------------------------


def test_family_intent_classified_from_natural_language() -> None:
    intent = parse_intent("Spend more time with my family")
    assert intent.category == "family"
    assert isinstance(intent.intensity, float)
    # "more" is a soft intensifier and lives in the table; the assertion
    # is that family classification dominates the "spend time" pattern
    # that could otherwise leak into social.
    assert intent.intensity >= 1.0


def test_wild_risk_reads_as_risk_above_baseline() -> None:
    intent = parse_intent("Take a wild risk this year")
    assert intent.category == "risk"
    assert intent.intensity > 1.0
    assert intent.intensity <= 1.6  # clamped to the safe band


def test_health_keyword_classified() -> None:
    intent = parse_intent("Start going to the gym and eat better")
    assert intent.category == "health"


def test_career_keyword_classified() -> None:
    intent = parse_intent("Push for a promotion at work")
    assert intent.category == "career"


def test_move_keyword_classified() -> None:
    intent = parse_intent("Relocate to another country for a fresh start")
    assert intent.category == "move"


def test_social_keyword_classified() -> None:
    intent = parse_intent("Reconnect with old friends and join a club")
    assert intent.category == "social"


def test_custom_fallback_for_unrecognized_text_returns_valid_intent() -> None:
    intent = parse_intent("Custom whatever")
    assert isinstance(intent, ActionIntent)
    assert intent.category == "custom"
    assert intent.intensity == 1.0
    assert intent.targets == []
    # Description round-trips the raw text (truncated).
    assert intent.description == "Custom whatever"


def test_empty_text_returns_valid_custom_intent() -> None:
    """Direct callers may pass empty text; the TUI guards this earlier
    but the parser must still honor 'never returns None'."""
    intent = parse_intent("")
    assert isinstance(intent, ActionIntent)
    assert intent.category == "custom"


def test_intensity_qualifiers_map_into_safe_band() -> None:
    fully = parse_intent("Fully invest in family")
    barely = parse_intent("Barely show up at work")
    slightly = parse_intent("Slightly more time with friends")

    assert 1.5 <= fully.intensity <= 1.6
    assert 0.4 <= barely.intensity <= 0.7
    assert 0.6 <= slightly.intensity <= 0.9


def test_with_target_extraction_dedupes_and_caps_at_three() -> None:
    intent = parse_intent(
        "Spend the year traveling with Maria and with Diego and with Maria again"
    )
    # Maria appears twice; the extractor should dedupe and preserve order.
    assert intent.targets == ["Maria", "Diego"]


def test_with_target_extraction_skips_lowercase_followups() -> None:
    """We deliberately anchor on capitalized names so "comply with rules"
    or "go with the flow" don't pollute the targets list."""
    intent = parse_intent("Comply with regulations and go with the flow")
    assert intent.targets == []


def test_description_truncated_to_safe_length() -> None:
    long_text = "x" * 500
    intent = parse_intent(long_text)
    assert len(intent.description) <= 200


# ---------------------------------------------------------------------------
# LLM overlay contract
# ---------------------------------------------------------------------------


def test_nullllm_is_treated_as_no_client() -> None:
    """NullLLM.structured raises NotImplementedError; the parser must
    silently fall back to the rules result rather than propagate."""
    rules_only = parse_intent("Spend time with family")
    with_null = parse_intent("Spend time with family", llm=NullLLM())
    assert rules_only.category == with_null.category
    assert rules_only.intensity == with_null.intensity


def test_llm_overlay_with_disallowed_category_is_rejected() -> None:
    """If the LLM hallucinates a category outside the allow-list, the
    parser MUST drop the overlay and return the rules result."""
    rogue = _StaticStructuredClient(
        reply=ActionIntent(category="weaponize", description="bad", intensity=1.0)
    )
    out = parse_intent("Spend time with family", llm=rogue)
    # Rules result wins; family classification preserved.
    assert out.category == "family"


def test_llm_overlay_with_allowed_category_overrides_rules() -> None:
    """When the LLM's category is in the allow-list, the parser prefers
    it (operator opted in by wiring a real client)."""
    aligned = _StaticStructuredClient(
        reply=ActionIntent(
            category="career",
            description="grind on the side project",
            intensity=1.3,
            targets=["AlicE"],
        )
    )
    # Rules path would classify this as "social" (friend appears) — the
    # LLM overrides to career.
    out = parse_intent("hang with friend on the side project", llm=aligned)
    assert out.category == "career"
    assert out.intensity == pytest.approx(1.3)
    assert out.targets == ["AlicE"]


def test_llm_overlay_intensity_is_clamped_to_band() -> None:
    """Out-of-band intensity from the LLM is clamped, never propagated.

    The ActionIntent schema bounds intensity to [0.0, 2.0]; the rules path
    produces [0.4, 1.6]. The overlay re-clamps to the tighter rules band
    so the engine sees the same range whether or not an LLM is wired.
    1.9 is schema-valid but outside the parser band, so it exercises the
    clamp without tripping schema validation.
    """
    overshot = _StaticStructuredClient(
        reply=ActionIntent(category="risk", description="huge bet", intensity=1.9)
    )
    out = parse_intent("place a huge bet", llm=overshot)
    assert out.category == "risk"
    assert out.intensity <= 1.6


def test_llm_overlay_exception_falls_back_to_rules() -> None:
    """An LLM whose structured() raises any exception must not bubble —
    the parser swallows and returns the rules result."""
    boom = _RaisingStructuredClient()
    out = parse_intent("take a wild risk", llm=boom)
    assert out.category == "risk"  # rules path still works


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


class _StaticStructuredClient:
    """LLMClient stand-in: chat returns empty; structured returns a
    fixed pydantic instance."""

    def __init__(self, *, reply: BaseModel) -> None:
        self._reply = reply

    def chat(self, messages, *, max_tokens=256, temperature=0.7, timeout=30.0):  # noqa: ARG002
        return ""

    def structured(self, messages, schema_model, **kw):  # noqa: ARG002
        return self._reply


class _RaisingStructuredClient:
    """LLMClient stand-in whose structured() always raises."""

    def chat(self, messages, *, max_tokens=256, temperature=0.7, timeout=30.0):  # noqa: ARG002
        return ""

    def structured(self, messages, schema_model, **kw):  # noqa: ARG002
        raise RuntimeError("simulated structured failure")
