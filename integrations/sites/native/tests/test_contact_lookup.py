"""Read-only identities beyond the ranked window. Disposable v0.36.3 lives only."""
import unittest

from aetherweave.simulation import conversational, living_relationships
from test_outing_context import act, world


class ContactLookup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        turn = act(None, 0, "start_life", dict(seed=826420))
        for revision in range(1, 22):
            first = turn["card"]["choices"][0]["id"]
            turn = act(turn["checkpoint"], revision, "play_one_year", dict(choice_id=first))
        cls.state = world(turn["checkpoint"])

    def setUp(self):
        self.before = self.state.model_dump_json()

    def tearDown(self):
        self.assertEqual(self.before, self.state.model_dump_json())

    def lookup(self, **kwargs):
        return conversational.voice_plan(self.state, 22, objective="relationship", **kwargs)

    def test_namesake_inside_and_outside_window(self):
        ranked = {c["id"] for c in living_relationships.contacts(self.state)}
        found = self.lookup(contact_name="  OMAR ")
        matches = {c["target_id"] for c in found["contact_matches"]}
        self.assertTrue(matches & ranked)
        self.assertTrue(matches - ranked)
        self.assertEqual(len(matches), 3)
        self.assertIsNone(found["contact"])
        self.assertIsNone(found["next_tool"])
        self.assertEqual(found["choices"], [])
        for key in sorted(matches):
            name = self.state.characters[key].name
            self.assertEqual(self.lookup(contact_name=name)["contact"]["target_id"], key)
            self.assertEqual(self.lookup(target_id=key)["contact"]["name"], name)

    def test_unknown_mismatch_and_unlinked(self):
        hidden = next(i for i in self.state.characters if i != self.state.protagonist_id
                      and not living_relationships._known(self.state, i))
        for query in (dict(target_id=hidden), dict(target_id=self.state.protagonist_id),
                      dict(contact_name="Kenji Rivera", target_id="peer_2005_0"),
                      dict(contact_name="*"), dict(contact_name="Ken")):
            result = self.lookup(**query)
            self.assertEqual(result["contact_matches"], [])
            self.assertIsNone(result["contact"])
            self.assertIsNone(result["next_tool"])
            self.assertIn("No existing contact", result["blocker"])

    def test_limits_and_unavailable_turn(self):
        for query in (dict(target_id="x"*201), dict(contact_name="x"*161)):
            with self.assertRaises(ValueError):
                self.lookup(**query)
        for revision, blocked in ((22, True), (1000, False)):
            view = conversational.voice_plan(self.state, revision, objective="relationship",
                                              contact_name="Omar Chen", blocked=blocked)
            self.assertEqual(view["contact_matches"], [])
            self.assertIsNone(view["next_tool"])


if __name__ == "__main__":
    unittest.main()
