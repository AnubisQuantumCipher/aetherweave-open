"""Regression checks for choices and births observed in live MCP play."""

import random
import unittest

from aetherweave.agents.family import FamilyAgent
from aetherweave.mcp_server import _resolve_turn_choice, _turn_choices
from aetherweave.models import FamilyTree, Relationship
from aetherweave.simulation.engine import create_initial_world
from aetherweave.simulation.events import EventCurator


class _ZeroRoll(random.Random):
    def random(self):
        return 0.0


class TestMcpPlaytestGrounding(unittest.TestCase):
    def test_childhood_social_menu_is_not_reclassified_as_family(self):
        world = create_initial_world(42)
        choice = next(row for row in _turn_choices(world) if row["category"] == "social")
        action = _resolve_turn_choice(world, choice["choice"])
        self.assertEqual((action.category, action.intensity), ("social", 1.0))
        self.assertEqual(_resolve_turn_choice(world, "Spend time with my family").category, "family")
        self.assertEqual(
            _resolve_turn_choice(world, choice["choice"], category="family").category,
            "family",
        )

    def test_health_menu_keeps_the_intensity_it_offers(self):
        world = create_initial_world(42)
        world.current_year += 30
        world.protagonist().health.stress_load = 0.6
        choice = next(row for row in _turn_choices(world) if row["category"] == "health")
        for category in (None, "health"):
            action = _resolve_turn_choice(world, choice["choice"], category=category)
            self.assertEqual((action.category, action.intensity), ("health", 1.2))

    def test_birth_is_owned_by_the_family_engine_not_the_random_catalog(self):
        self.assertNotIn("mid_first_child", {row.id for row in EventCurator().catalog()})
        world = create_initial_world(42)
        world.current_year = world.protagonist().birth_year + 35
        p = world.protagonist()
        spouse = next(c for c in world.characters.values() if c.id.startswith("friend_"))
        for a, b in [(p.id, spouse.id), (spouse.id, p.id)]:
            world.graph.upsert(Relationship(from_id=a,to_id=b,affection=80.,trust=80.,
                last_interact_year=world.current_year,salience=2.,history=[
                    {"year":world.current_year-5,"kind":"romantic_start","delta_aff":0.,
                     "delta_trust":0.,"summary":"fixture"}]))
        self.assertIsNotNone(FamilyAgent()._maybe_marriage(world,world.current_year,35,_ZeroRoll()))
        event = FamilyAgent()._maybe_child(world, world.current_year, _ZeroRoll())
        self.assertIsNotNone(event)
        self.assertEqual(event.title, "Child born")
        self.assertIn("birth", event.tags)
        child_id = event.involved[0]
        self.assertEqual(world.characters[child_id].birth_year, event.year)
        tree = FamilyTree.from_graph(world.graph, character_ids=world.characters.keys())
        self.assertIn(child_id, tree.children_of(world.protagonist_id))
