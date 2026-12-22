"""LLM fallback classifier for free-text authored actions.

Pins:
  * ``NullLLM`` (and missing client) returns None — caller falls through
    to the regex catch-all.
  * A working stub LLM returns a ClassifiedAction with clamped fields.
  * Severity label "catastrophic" from the LLM is downgraded to MAJOR —
    we never let the LLM author the line-that-cannot-be-uncrossed.
  * karma_delta is clamped to [-30, +20] regardless of LLM output.
  * Any exception from ``llm.structured()`` returns None.
  * ``classify_action`` with no regex match + a stub LLM returns the
    stub's result tagged ``llm_classified``.
  * ``classify_action`` with no regex match + NullLLM still returns the
    catch-all (decision category, freeform tag).
"""
from __future__ import annotations

from typing import Any

import pytest

from aetherweave.llm.client import NullLLM
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_MAJOR,
    SEVERITY_MINOR,
    SEVERITY_MODERATE,
    ClassifiedAction,
    classify_action,
)
from aetherweave.simulation.llm_classifier import LlmClassification, llm_classify


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def world() -> WorldState:
    """Minimal WorldState — mirrors the test_patterns_dark_crime helper."""
    prot = Character(
        id="prot_test",
        name="Tester",
        birth_year=1990,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=909,
        current_year=2020,
        protagonist_id=prot.id,
        characters={prot.id: prot},
    )


def _payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "category": "chaos",
        "title": "A wild year",
        "severity_label": "major",
        "karma_delta": -10.0,
        "tags": ["wild", "chaos"],
        "impacts_stress": 0.1,
        "impacts_mental": -5.0,
        "impacts_vitality": -3.0,
        "ripple_horizon": 3,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# llm_classify direct unit tests
# ---------------------------------------------------------------------------


def test_llm_classify_with_none_returns_none(world: WorldState) -> None:
    assert llm_classify("anything", world, None) is None


def test_llm_classify_with_nullllm_returns_none(world: WorldState) -> None:
    assert llm_classify("anything", world, NullLLM()) is None


def test_llm_classify_with_stub_returns_classified_action(world: WorldState) -> None:
    stub = _StaticStructuredClient(reply=LlmClassification(**_payload(
        category="chaos",
        severity_label="major",
        karma_delta=-20.0,
        tags=["arson", "ritual"],
    )))
    out = llm_classify("ritual fire dance", world, stub)
    assert isinstance(out, ClassifiedAction)
    assert out.category == "chaos"
    assert out.severity == SEVERITY_MAJOR
    assert out.karma_delta == pytest.approx(-20.0)
    # Canonical markers prepended; LLM tags preserved after.
    assert out.tags[:2] == ["llm_classified", "authored"]
    assert "arson" in out.tags and "ritual" in out.tags


def test_severity_catastrophic_clamps_to_major(world: WorldState) -> None:
    """The LLM is never trusted with the line that cannot be uncrossed."""
    stub = _StaticStructuredClient(reply=LlmClassification(**_payload(
        severity_label="catastrophic",
    )))
    out = llm_classify("any text", world, stub)
    assert out is not None
    assert out.severity == SEVERITY_MAJOR


def test_karma_delta_99_clamps_to_20(world: WorldState) -> None:
    stub = _StaticStructuredClient(reply=LlmClassification(**_payload(
        karma_delta=99.0,
    )))
    out = llm_classify("saintly text", world, stub)
    assert out is not None
    assert out.karma_delta == pytest.approx(20.0)


def test_karma_delta_neg_99_clamps_to_neg_30(world: WorldState) -> None:
    stub = _StaticStructuredClient(reply=LlmClassification(**_payload(
        karma_delta=-99.0,
    )))
    out = llm_classify("demonic text", world, stub)
    assert out is not None
    assert out.karma_delta == pytest.approx(-30.0)


def test_exception_from_structured_returns_none(world: WorldState) -> None:
    boom = _RaisingStructuredClient()
    assert llm_classify("anything", world, boom) is None


# ---------------------------------------------------------------------------
# classify_action integration with the LLM fallback
# ---------------------------------------------------------------------------


def test_classify_action_no_regex_with_stub_uses_llm(world: WorldState) -> None:
    """Free-text the regex doesn't match falls through to the LLM."""
    stub = _StaticStructuredClient(reply=LlmClassification(**_payload(
        category="social",
        title="The garden bloomed",
        severity_label="moderate",
        karma_delta=3.0,
        tags=["garden", "neighbors"],
    )))
    text = "I tended my neighbors' rooftop garden through the whole summer"
    out = classify_action(text, world, llm=stub)
    assert out.category == "social"
    assert out.severity == SEVERITY_MODERATE
    assert "llm_classified" in out.tags
    assert "garden" in out.tags


def test_classify_action_no_regex_with_nullllm_falls_back_to_catchall(
    world: WorldState,
) -> None:
    """NullLLM is treated like no LLM — the catch-all still runs."""
    text = "I tended my neighbors' rooftop garden through the whole summer"
    out = classify_action(text, world, llm=NullLLM())
    # Catch-all signature: decision category, freeform tag, mild karma drift.
    assert out.category == "decision"
    assert "freeform" in out.tags
    assert "llm_classified" not in out.tags
    assert out.severity == SEVERITY_MODERATE
    assert out.karma_delta == pytest.approx(-0.5)


def test_classify_action_regex_match_skips_llm(world: WorldState) -> None:
    """When the regex matches, the LLM is never consulted."""
    stub = _StaticStructuredClient(reply=LlmClassification(**_payload(
        category="social",
        karma_delta=99.0,
    )))
    out = classify_action("murder a man", world, llm=stub)
    # Regex murder path wins; the stub's clamp-bound karma_delta does
    # not appear.
    assert "murder" in out.tags
    assert out.karma_delta == pytest.approx(-40.0)


# ---------------------------------------------------------------------------
# Test helpers (mirrors test_nl_parse.py pattern)
# ---------------------------------------------------------------------------


class _StaticStructuredClient:
    """LLMClient stand-in: chat returns empty; structured returns a
    fixed pydantic instance."""

    def __init__(self, *, reply: Any) -> None:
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


# Touch SEVERITY_MINOR so linters don't flag the import as unused — it's
# part of the surface this test pins by re-exporting.
_ = SEVERITY_MINOR
