"""Provenance metadata on Event — origin + cause_id for audit trail."""
from __future__ import annotations

from aetherweave.models.state import Event, tag_origin


def _base_event(**overrides) -> Event:
    # Helper — keeps individual tests focused on the provenance fields.
    data = dict(
        year=2026,
        category="career",
        title="Started new job",
        description="Joined a small startup.",
    )
    data.update(overrides)
    return Event(**data)


def test_event_default_origin_is_legacy():
    e = _base_event()
    assert e.origin == "legacy"
    assert e.cause_id is None


def test_event_authored_origin_roundtrips_through_json():
    e = _base_event(origin="authored")
    payload = e.model_dump_json()
    reloaded = Event.model_validate_json(payload)
    assert reloaded.origin == "authored"
    assert reloaded.cause_id is None


def test_existing_shape_event_constructor_still_works():
    # No origin / cause_id passed — represents pre-provenance saves
    # that must still load clean.
    e = Event(
        year=2020,
        category="health",
        title="Mild flu",
        description="Bedridden for a week.",
    )
    assert e.origin == "legacy"
    assert e.cause_id is None


def test_tag_origin_returns_new_event_and_does_not_mutate_input():
    original = _base_event()
    tagged = tag_origin(original, "autoplay")
    # New instance, original untouched.
    assert tagged is not original
    assert original.origin == "legacy"
    assert original.cause_id is None
    assert tagged.origin == "autoplay"
    assert tagged.cause_id is None


def test_cause_id_defaults_none_and_accepts_int():
    e_default = _base_event()
    assert e_default.cause_id is None

    e_cascade = _base_event(origin="cascade:7", cause_id=7)
    assert e_cascade.cause_id == 7
    assert e_cascade.origin == "cascade:7"

    tagged = tag_origin(_base_event(), "cascade:12", cause_id=12)
    assert tagged.cause_id == 12
    assert tagged.origin == "cascade:12"


def test_event_with_agent_origin_validates_clean():
    e = _base_event(origin="agent:career")
    assert e.origin == "agent:career"
    # And it round-trips, confirming the free-form prefix string is fine.
    reloaded = Event.model_validate_json(e.model_dump_json())
    assert reloaded.origin == "agent:career"
