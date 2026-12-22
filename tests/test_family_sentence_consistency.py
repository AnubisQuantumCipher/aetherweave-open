"""Family state cannot change behind the Director's sentence event filter."""
import random
import unittest
from unittest.mock import patch

from aetherweave.agents.family import FamilyAgent
from aetherweave.models import Character, CrimeRecord, Relationship
from aetherweave.simulation.engine import Director, create_initial_world


def run_year(*, married: bool, sentence_active: bool):
    world = create_initial_world(73, name="Test Parent")
    protagonist = world.protagonist()
    year = world.current_year = protagonist.birth_year + 35
    partner = Character(id="partner-test", name="Test Partner", birth_year=year - 35)
    world.characters[partner.id] = partner
    world.graph.upsert(Relationship(
        from_id=protagonist.id, to_id=partner.id, affection=95.0, trust=95.0,
        history=[{"kind": "romantic_start", "year": year - 5}],
    ))
    if married:
        protagonist.values_alignment["marriage_year"] = float(year - 3)
    protagonist.criminal_history.append(CrimeRecord(
        year=year - (1 if sentence_active else 2), kind="test conviction",
        severity=0.2, caught=True, sentence_years=2,
    ))
    initial_characters = set(world.characters)
    # Both the ordinary marriage and birth rolls succeed on this stream.
    # Other RNG categories keep the actual simulation implementation.
    from aetherweave.simulation.engine import make_rng

    def fixed_rng(seed, tick_year, category):
        if category == "family":
            return random.Random(31)
        return make_rng(seed, tick_year, category)

    with patch("aetherweave.simulation.engine.make_rng", side_effect=fixed_rng):
        Director(world, agents=[FamilyAgent()]).run_year()
    return world, set(world.characters) - initial_characters


class TestFamilySentenceConsistency(unittest.TestCase):
    def test_no_unrecorded_child_during_sentence(self):
        world, newborns = run_year(married=True, sentence_active=True)
        assert not newborns
        assert not any("birth" in e.tags for e in world.event_log)

    def test_no_unrecorded_marriage_during_sentence(self):
        world, _ = run_year(married=False, sentence_active=True)
        assert "marriage_year" not in world.protagonist().values_alignment
        assert not any("marriage" in e.tags for e in world.event_log)

    def test_birth_resumes_at_sentence_end_with_matching_event(self):
        world, newborns = run_year(married=True, sentence_active=False)
        births = [e for e in world.event_log if "birth" in e.tags]
        assert len(newborns) == len(births) == 1
        child_id = next(iter(newborns))
        assert child_id in births[0].involved
        assert births[0].year == world.characters[child_id].birth_year
        assert world.graph.get(world.protagonist_id, child_id) is not None

    def test_marriage_resumes_at_sentence_end_with_matching_event(self):
        world, _ = run_year(married=False, sentence_active=False)
        marriages = [e for e in world.event_log if "marriage" in e.tags]
        assert len(marriages) == 1
        assert world.protagonist().values_alignment["marriage_year"] == marriages[0].year
