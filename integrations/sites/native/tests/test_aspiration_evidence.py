"""Disposable campaign and modeled family events. No real player state."""
import json
import random
import unittest

from aetherweave.agents.aspirations_agent import load_aspirations_catalog
from aetherweave.agents.family import FamilyAgent
from aetherweave.models.state import Character, WorldState
from aetherweave.models.relationships import Relationship
from aetherweave.simulation import living_relationships as rel
from legacy import open_legacy
from test_outing_context import act, engine, world, digest


def campaign():
    cp = act(None, 0, "start_life", dict(seed=678123))["checkpoint"]
    for rev in range(1, 18):
        if rev in (1, 6, 11):
            step = dict(kind="study" if rev == 1 else "practice", subject="" if rev == 1 else "programming",
                        minutes=60 if rev == 1 else 480, amount_cents=0)
            args = dict(kind="everyday", parameters=dict(actions=[step], budget_cents=0))
            q = engine.inspect(cp, operation="preview_life_action", args=args)
            result = act(cp, rev, "life_action_decide", dict(args, offer_digest=q["offer_digest"]))
        elif rev == 2:
            args = dict(mode="social", target_id="friend_1_of_prot_678123", activities=["park", "study"], budget_cents=0)
            q = engine.inspect(cp, operation="preview_living_moment", args=args)
            result = act(cp, rev, "living_moment_decide", dict(args, offer_digest=q["offer_digest"]))
        else:
            plan = "social_time" if rev == 3 else "health_focus" if rev in (4, 5, 7) else "practice:programming"
            result = act(cp, rev, "play_planned_year", dict(plan_id=plan))
        cp = result["checkpoint"]
        yield rev+1, result


def family():
    parent = Character(id="p", name="Parent", birth_year=1970, is_protagonist=True)
    partner = Character(id="n", name="Partner", birth_year=1971)
    w = WorldState(seed=47, current_year=2000, protagonist_id="p",
                   characters={"p": parent, "n": partner}, schema_version=2)
    for a, b in (("p", "n"), ("n", "p")):
        w.graph.upsert(Relationship(from_id=a, to_id=b, trust=82., affection=78.,
                                    last_interact_year=2000, history=[dict(kind="romantic_start", year=1994)]))
    agent = FamilyAgent()
    w.event_log.append(agent._maybe_marriage(w, 2000, 30, random.Random(1)))
    w.current_year = 2001
    w.event_log.append(agent._create_child(w, 2001, random.Random(2), "n", partner.traits))
    return w


def review(w, i):
    return rel.aspiration_review(w, i)["aspiration_review"]


class AspirationEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_data = dict(campaign())

    def test_terra(self):
        expected = {16: "5a0863bac3395cb35158801e965f2a79d06bcf8eb77e87caa6a1527b4bac5279",
                    17: "926cef87e655665463170f26066833366ce85527670932886b402df18ec63001"}
        for rev, sha in expected.items():
            cp = self.run_data[rev]["checkpoint"]
            self.assertEqual(digest(json.loads(engine.unpack(cp))["active"]), sha)
        w = world(cp)
        before = w.model_dump_json()
        self.assertEqual(w.event_log[40].title, "Milestone: Married")
        self.assertEqual(w.protagonist().aspirations[0].progress, 1/3)
        x = review(w, 40)
        self.assertEqual(x["status"], "unsubstantiated")
        self.assertEqual(x["npc_examples"], [16, 39])
        self.assertEqual(x["evidence_indices"], [])
        args = dict(revision=17, protagonist_id=w.protagonist_id, event_index=40,
                    event_year=2011, expected_title="Milestone: Married")
        hit = engine.inspect(cp, operation="recorded_event_evidence", args=args)
        self.assertEqual(hit["event"]["aspiration_review"], x)
        self.assertEqual(hit["event"]["description"], w.event_log[40].description)
        for bad in (dict(revision=16), dict(protagonist_id="wrong"), dict(expected_title="Married")):
            denied = engine.inspect(cp, operation="recorded_event_evidence", args={**args, **bad})
            self.assertIn("error", denied)
        self.assertEqual(w.model_dump_json(), before)
        self.assertEqual(engine.validate_portable(cp, 17)["story"], self.run_data[17]["card"]["story"])
        status = engine.inspect(self.run_data[18]["checkpoint"], operation="relationship_journey_status")
        self.assertEqual(status["stage"], "unstarted")
        self.assertIsNone(status["journey"])
        self.assertEqual(status["recorded_commitments"], [])

    def test_family_and_succession(self):
        w = family()
        award = world(self.run_data[17]["checkpoint"]).event_log[40]
        award.actor_id, award.year = "p", 2001
        w.event_log.append(award)
        child = award.model_copy(deep=True)
        child.tags[-1] = "fam_first_child"
        child.title = "Milestone: First Child"
        w.event_log.append(child)
        self.assertEqual(review(w, 2)["evidence_indices"], [0])
        self.assertEqual(review(w, 3)["evidence_indices"], [1])
        w.current_year = 2021
        w.protagonist().death_year = 2021
        open_legacy(w, w.event_log[1].involved[0])
        restored = WorldState.model_validate_json(w.model_dump_json())
        for i in (2, 3):
            x = review(restored, i)
            self.assertEqual(x["status"], "separate_records")
            self.assertFalse(x["current_protagonist"])
            self.assertEqual(x["recipient_id"], "p")
        child = restored.event_log[3].model_copy(deep=True)
        child.actor_id = restored.protagonist_id
        child.year = 2021
        restored.event_log.append(child)
        self.assertEqual(review(restored, len(restored.event_log)-1)["status"], "unsubstantiated")

    def test_legacy_and_unrelated(self):
        w = family()
        award = world(self.run_data[17]["checkpoint"]).event_log[40]
        award.actor_id, award.year = "p", 2001
        w.event_log.append(award)
        for change in (dict(actor_id=None), dict(actor_id="n"), dict(origin="authored"),
                       dict(year=2002), dict(involved=["p", "p"]), dict(tags=["wedding","marriage","ceremony"])):
            altered = w.model_copy(deep=True)
            altered.event_log[0] = altered.event_log[0].model_copy(update=change)
            self.assertEqual(review(altered, 2)["status"], "unsubstantiated")
        award.actor_id = None
        award.description = "Parent reaches a milestone."
        row = rel.world_updates(w, 1)["events"][0]
        self.assertIsNone(row["actor_id"])
        self.assertEqual(row["aspiration_review"]["status"], "label_only")

    def test_repeated_birth_and_missing_link(self):
        w = family()
        for _ in range(2):
            w.event_log.append(w.event_log[1].model_copy(deep=True))
        award = world(self.run_data[17]["checkpoint"]).event_log[40]
        award.actor_id, award.year = "p", 2001
        award.tags[-1] = "fam_growing"
        w.event_log.append(award)
        self.assertEqual(review(w, 4)["evidence_indices"], [1])
        self.assertEqual(review(w, 4)["status"], "unsubstantiated")
        w.graph.get("p", w.event_log[1].involved[0]).history = []
        self.assertEqual(review(w, 4)["evidence_indices"], [])
        for invalid in (-1, True, len(w.event_log)):
            with self.assertRaises(ValueError):
                rel.aspiration_review(w, invalid)

    def test_exact_wedding_contract(self):
        from aetherweave.simulation import everyday_agency as day
        from aetherweave.simulation import relationship_journey as journey
        from aetherweave.simulation import shared_journeys as trips
        p = Character(id="p", name="Player", birth_year=1975, is_protagonist=True)
        n = Character(id="n", name="Companion", birth_year=1977)
        w = WorldState(seed=47, current_year=2000, protagonist_id="p",
                       characters={"p": p, "n": n}, schema_version=2)
        p.finances.post("liquid_savings", credit=2_000_000)
        for a, b in (("p", "n"), ("n", "p")):
            w.graph.upsert(Relationship(from_id=a, to_id=b, trust=80., affection=65., last_interact_year=2000))
        for action in ("invite_date", "commit_relationship"):
            rel.interact(w, "n", "appreciate")
            q = journey.preview(w, "n", action)
            self.assertEqual(q["response"], "accept")
            journey.decide(w, "n", action, q["offer_digest"])
            if action == "invite_date":
                w.current_year += 1
        trip = dict(target_id="n", days=30, scope="international", mode="date", budget_cents=1_500_000)
        plan = trips.preview(w, **trip)
        self.assertEqual(plan["response"], "accept")
        trips.decide(w, **trip, offer_digest=plan["offer_digest"])
        proposal = trips.preview_proposal(w, "n")
        self.assertEqual(proposal["response"], "accept")
        trips.decide_proposal(w, "n", proposal["offer_digest"])
        step = dict(kind="wedding", subject="n", minutes=120, amount_cents=0)
        q = day.preview(w, [step], 40000)
        self.assertEqual(q["outcomes"][0]["response"], "accept")
        day.decide(w, [step], 40000, q["offer_digest"])
        award = world(self.run_data[17]["checkpoint"]).event_log[40]
        award.actor_id, award.year = "p", w.current_year
        w.event_log.append(award)
        x = review(w, len(w.event_log)-1)
        self.assertEqual(x["status"], "separate_records")
        self.assertEqual(w.event_log[x["evidence_indices"][0]].tags[:2], ["everyday_agency", "step"])

    def test_catalog_coverage(self):
        catalog = load_aspirations_catalog()
        self.assertEqual(len(catalog), 14)
        self.assertEqual({m.target_tag for t in catalog for m in t.milestones}, {
            "birth", "marriage", "skill_milestone", "creative_success", "promo", "volunteer",
            "study_milestone", "athletic_milestone", "new_tie", "move", "leadership", "cultural"})
        w = world(self.run_data[17]["checkpoint"])
        for t in catalog:
            for m in t.milestones:
                w.event_log[40].tags = ["aspiration", "milestone", t.id, m.id]
                self.assertNotEqual(review(w, 40)["status"], "separate_records")
            w.event_log[40].tags = ["aspiration", "achievement", t.id]
            self.assertEqual(review(w, 40)["status"], "label_only")


if __name__ == "__main__":
    unittest.main()
