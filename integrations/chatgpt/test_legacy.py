"""Deterministic balance, relationship, and event checks for the heir decision."""

import random
import unittest

from aetherweave.agents.family import FamilyAgent
from aetherweave.models import Event, Relationship
from aetherweave.simulation.engine import create_initial_world

from legacy import eligible_heirs, open_legacy, resolve_legacy


class ZeroRoll(random.Random):
    def random(self):
        return 0.0


class LegacyTest(unittest.TestCase):
    def fixture(self, cash=10_000.0):
        world = create_initial_world(42)
        parent = world.protagonist()
        # A v2 test family must actually have an eligible, recorded union.
        partner = next(c for c in world.characters.values() if c.id.startswith("friend_"))
        world.current_year = 2025
        for src, dst in ((parent.id, partner.id), (partner.id, parent.id)):
            world.graph.upsert(Relationship(from_id=src, to_id=dst,
                affection=80., trust=80., last_interact_year=2025, salience=2.5,
                history=[{"year": 2020, "kind": "romantic_start",
                          "delta_aff": 0., "delta_trust": 0., "summary": "fixture"}]))
        union = FamilyAgent()._maybe_marriage(world, 2025, 30, ZeroRoll())
        self.assertIsNotNone(union)
        world.event_log.append(union)
        for year in (2028, 2031):
            world.current_year = year
            birth = FamilyAgent()._maybe_child(world, year, ZeroRoll())
            self.assertIsNotNone(birth)
            world.event_log.append(birth)
        world.current_year = 2061
        parent.death_year = 2060
        parent.finances.liquid_savings = cash
        world.event_log.append(Event(
            year=2050, category="social", title="Family dinner",
            description="The family ate together.", involved=[parent.id],
            origin="rule:test_fixture",
        ))
        return world, eligible_heirs(world)

    def test_share_and_keep_have_different_real_consequences(self):
        parent, kids = self.fixture()
        parent_before = parent.model_dump(mode="json")
        self.assertEqual(len(kids), 2)
        staged = parent.model_copy(deep=True)
        legacy = open_legacy(staged, kids[0].id)
        self.assertEqual(legacy.memory["title"], "Family dinner")
        self.assertEqual(legacy.inherited_cents, 500_000)
        self.assertEqual(legacy.share_cents, 50_000)
        sibling, heir = staged.characters[kids[1].id], staged.protagonist()
        balances = heir.finances.liquid_savings, sibling.finances.liquid_savings
        keep_world = staged.model_copy(deep=True)
        resolve_legacy(keep_world, legacy, "keep")
        self.assertEqual(keep_world.protagonist().finances.liquid_savings, balances[0])
        self.assertEqual(keep_world.characters[sibling.id].finances.liquid_savings, balances[1])
        resolve_legacy(staged, legacy, "share")
        self.assertEqual(heir.finances.liquid_savings, balances[0] - 500)
        self.assertEqual(sibling.finances.liquid_savings, balances[1] + 500)
        self.assertEqual(staged.graph.get(sibling.id, heir.id).history[-1]["delta_trust"], 5)
        self.assertEqual(staged.current_year, parent.current_year)
        self.assertEqual(staged.event_log[-1].origin, "rule:legacy_playtest")
        self.assertEqual(parent.model_dump(mode="json"), parent_before)

    def test_nonpositive_estate_does_not_offer_sharing(self):
        # Negative net estate is valid as debt, not a negative cash stock.
        parent, kids = self.fixture(cash=0.0)
        parent.protagonist().finances.debt_principal = 100.0
        legacy = open_legacy(parent, kids[0].id)
        self.assertEqual(legacy.inherited_cents, 0)
        self.assertEqual([c["id"] for c in legacy.card()["choices"]], ["keep"])
        prior = parent.model_dump(mode="json")
        with self.assertRaises(ValueError):
            resolve_legacy(parent, legacy, "share")
        self.assertEqual(parent.model_dump(mode="json"), prior)


    def test_negative_legacy_cash_refuses_without_change(self):
        parent, kids = self.fixture(cash=-100.0)
        prior = parent.model_dump_json()
        with self.assertRaises(ValueError):
            open_legacy(parent, kids[0].id)
        self.assertEqual(parent.model_dump_json(), prior)


if __name__ == "__main__":
    unittest.main()
