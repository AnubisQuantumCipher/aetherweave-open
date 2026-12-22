"""Confidence + ambiguity-hint surface for the action classifier.

Pins:
  * A regex match lands at confidence 0.9 with no ambiguity_hint.
  * The LLM fallback (stubbed) lands at confidence 0.7 with no hint.
  * The LLM returning a non-canonical category downgrades confidence
    to 0.4 and attaches a "did you mean one of: ..." hint.
  * The silent catchall lands at confidence <= 0.3 and lists at least
    one near-match pattern stem in the ambiguity hint.
  * ``author_event`` surfaces both ``confidence`` and ``ambiguity_hint``
    in its return payload.
  * Low-confidence + moderate-severity events carry the
    ``low_confidence_classification`` tag; high-confidence regex
    matches do NOT carry that tag.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from aetherweave import mcp_server
from aetherweave.llm.client import NullLLM
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_MODERATE,
    ClassifiedAction,
    classify_action,
)
from aetherweave.simulation.llm_classifier import LlmClassification


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def world() -> WorldState:
    """Minimal WorldState — mirrors test_llm_classifier.py's helper."""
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


@pytest.fixture
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Sandbox the persistence layer so MCP calls do not litter $HOME."""
    box = tmp_path / "AetherWeave"
    box.mkdir(parents=True, exist_ok=True)
    import aetherweave.persistence.store as store
    monkeypatch.setattr(store, "get_data_dir", lambda: box)
    yield box
    if box.exists():
        shutil.rmtree(box, ignore_errors=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _StubLLM:
    """Returns a fixed LlmClassification from structured() so the LLM
    fallback path exercises end-to-end without a network call.
    """

    def __init__(self, *, reply: LlmClassification) -> None:
        self._reply = reply

    def chat(self, messages, *, max_tokens=256, temperature=0.7, timeout=30.0):  # noqa: ARG002
        return ""

    def structured(self, messages, schema_model, **kw):  # noqa: ARG002
        return self._reply


def _llm_payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "category": "social",
        "title": "The garden bloomed",
        "severity_label": "moderate",
        "karma_delta": 3.0,
        "tags": ["garden", "neighbors"],
        "impacts_stress": 0.0,
        "impacts_mental": 0.0,
        "impacts_vitality": 0.0,
        "ripple_horizon": 2,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Direct classifier tests
# ---------------------------------------------------------------------------


def test_regex_match_lands_at_high_confidence(world: WorldState) -> None:
    """A clear regex hit ('murder') gets confidence 0.9 and no hint."""
    out = classify_action("I murder a stranger in cold blood", world)
    assert isinstance(out, ClassifiedAction)
    assert out.confidence == pytest.approx(0.9)
    assert out.ambiguity_hint is None
    # And it's the murder builder, not the catchall.
    assert "murder" in out.tags


def test_llm_fallback_lands_at_medium_confidence(world: WorldState) -> None:
    """No regex match + canonical-category LLM reply -> confidence 0.7."""
    stub = _StubLLM(reply=LlmClassification(**_llm_payload(
        category="social",
        tags=["garden"],
    )))
    text = "I tended my neighbors' rooftop garden through the whole summer"
    out = classify_action(text, world, llm=stub)
    assert out.confidence == pytest.approx(0.7)
    assert out.ambiguity_hint is None
    assert "llm_classified" in out.tags


def test_llm_non_canonical_category_downgrades_confidence(
    world: WorldState,
) -> None:
    """LLM returning a category we don't recognise -> 0.4 + hint."""
    stub = _StubLLM(reply=LlmClassification(**_llm_payload(
        category="cryptozoology",  # not in _ALLOWED_CATEGORIES
        tags=["forest", "weird"],
    )))
    text = "I went looking for sasquatch in the redwoods"
    out = classify_action(text, world, llm=stub)
    assert out.confidence == pytest.approx(0.4)
    assert out.ambiguity_hint is not None
    assert "cryptozoology" in out.ambiguity_hint
    # Rescued to a safe category so the rest of the sim stays well-typed.
    assert out.category == "decision"


def test_catchall_lands_at_low_confidence_with_hint(
    world: WorldState,
) -> None:
    """No regex match + no LLM -> catchall, confidence <= 0.3, hint set."""
    text = "I spent the year arranging my collection of bottle caps"
    out = classify_action(text, world, llm=NullLLM())
    assert out.confidence <= 0.3
    assert out.ambiguity_hint is not None
    assert out.ambiguity_hint.strip() != ""
    # The hint must list at least one near-match in single-quote form.
    assert "'" in out.ambiguity_hint
    # And the underlying classification is still the moderate catchall.
    assert "freeform" in out.tags
    assert out.severity == SEVERITY_MODERATE


# ---------------------------------------------------------------------------
# author_event MCP surface tests
# ---------------------------------------------------------------------------


def test_author_event_payload_surfaces_confidence_and_hint(
    sandbox: Path,
) -> None:
    """The MCP tool must include confidence + ambiguity_hint in its action."""
    minted = mcp_server.start_new_life(seed=7001, name="Confidence")
    life_id = minted["life_id"]
    res = mcp_server.author_event(
        life_id=life_id,
        description="murder a man behind the gas station",
    )
    action = res["action"]
    assert "confidence" in action
    assert "ambiguity_hint" in action
    # Regex murder hit -> high confidence, no hint.
    assert action["confidence"] == pytest.approx(0.9)
    assert action["ambiguity_hint"] is None


def test_low_confidence_event_carries_audit_tag(sandbox: Path) -> None:
    """A catchall-only authored event must carry the audit tag."""
    minted = mcp_server.start_new_life(seed=7002, name="Drifter")
    life_id = minted["life_id"]
    res = mcp_server.author_event(
        life_id=life_id,
        description="I spent the year arranging my collection of bottle caps",
    )
    # Confidence in payload is the catchall's 0.2.
    assert res["action"]["confidence"] <= 0.3
    # The authored event in the events list carries the audit tag.
    authored = [
        e for e in res["events"]
        if "authored" in e["tags"] and "freeform" in e["tags"]
    ]
    assert authored, "expected the catchall authored event to surface"
    assert any(
        "low_confidence_classification" in ev["tags"] for ev in authored
    ), "expected the low_confidence_classification tag on a catchall event"


def test_high_confidence_regex_event_omits_audit_tag(sandbox: Path) -> None:
    """A high-confidence regex match must NOT carry the audit tag."""
    minted = mcp_server.start_new_life(seed=7003, name="Decisive")
    life_id = minted["life_id"]
    res = mcp_server.author_event(
        life_id=life_id,
        description="murder a man behind the gas station",
    )
    authored = [e for e in res["events"] if "authored" in e["tags"]]
    assert authored, "expected the authored event to surface"
    for ev in authored:
        assert "low_confidence_classification" not in ev["tags"], (
            f"unexpected low_confidence_classification on confident event: {ev['tags']}"
        )
