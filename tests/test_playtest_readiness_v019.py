"""Independent first-player readiness defects are reproducible without live saves."""
from pathlib import Path
import re
import pytest

from aetherweave.simulation import create_initial_world, year_plan, conversational
from aetherweave.simulation import living_relationships as relations, relationship_journey as journey
from aetherweave.simulation.shared_ambitions import participant_blocker
from aetherweave.web_entrypoint import _INSTALL_HINT


def test_age_five_contact_scene_never_offers_adult_invitation_or_goal():
    world = create_initial_world(42)
    old = world.model_dump_json()
    people = relations.contacts(world)
    assert people
    for contact in people:
        target = contact["id"]
        scene = relations.scene(world, target)
        assert scene["invitation_blocker"] == journey.invitation_blocker(world, target)
        assert scene["invitation_blocker"]
        assert scene["shared_goal_participant_blocker"] == participant_blocker(world, target)
        assert scene["shared_goal_participant_blocker"]
        with pytest.raises(ValueError):
            journey.preview(world, target, "invite_date")
    assert world.model_dump_json() == old


def test_adult_contact_projection_matches_authoritative_offer_before_and_after_read():
    world = create_initial_world(417)
    for _ in range(13):
        year_plan.run(world, "health_focus")
    old = world.model_dump_json()
    status = journey.status(world)
    for contact in status["invitation_contacts"]:
        view = conversational.contact_brief(world, 14, contact["id"])
        assert (view["invitation_blocker"] is None) == contact["eligible"]
        assert view["invitation_blocker"] == contact["reason"]
        assert view["shared_goal_participant_blocker"] == participant_blocker(world, contact["id"])
        blocked = conversational.contact_brief(world, 14, contact["id"], blocked=True)
        assert blocked["invitation_blocker"] and blocked["shared_goal_participant_blocker"]
        assert not blocked["choices"]
    assert world.model_dump_json() == old


def test_official_download_path_not_unrelated_package_index():
    root = Path(__file__).resolve().parents[1]
    # Shell command examples or actual installed error messages must never
    # resolve the game by name from the unrelated package index.
    pattern = re.compile(r"(?m)^\s*(?:python(?:3)? -m )?(?:pip(?:3)?|uv pip) install\s+['\"]?aetherweave(?:\[|\s|['\"]|$)")
    for text in [(root / "README.md").read_text(), (root / "docs/player-quickstart.md").read_text(), _INSTALL_HINT]:
        assert pattern.search(text) is None
        assert "AnubisQuantumCipher/aetherweave-open" in text
    assert "unrelated" in _INSTALL_HINT
