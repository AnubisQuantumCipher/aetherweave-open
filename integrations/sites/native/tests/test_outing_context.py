"""Only disposable reference sessions. Capture mode runs on the sealed parent."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

import engine_case as engine
from aetherweave.agents.mentor_agent import MentorAgent
from aetherweave.simulation import living_moments as moments
from continuity import Session

PEER = "peer_2001_0"
MOTHER = "mother_of_prot_714289"
FRIEND = "friend_0_of_prot_714289"
OLD = "16f7f13343f2b6556caee1371d37ff28906541add15d3350c2a657cb23e57de7"
OLD_RESULT = "99137a3e32e648d500dfd10e41880d8a09522b8e86c2d6de92cffcc828756df1"


def digest(cp):
    return sha256(cp.encode()).hexdigest()


def act(cp, revision, action, args, *, refuse=False):
    data = dict(args, revision=revision) if revision else args
    job = dict(job_id="0"*64, action=action, args=data, checkpoint=cp,
               base_revision=revision, checkpoint_sha256=digest(cp) if cp else None)
    return engine.apply(job, report_refusal=refuse)


def outing(target, activity="park"):
    return dict(target_id=target, activities=[activity], mode="social", budget_cents=0)


def preview(cp, args):
    return engine.inspect(cp, operation="preview_living_moment", args=args)


def age_eight():
    cp = act(None, 0, "start_life", dict(seed=714289))["checkpoint"]
    for rev, target in [(1, MOTHER), (3, "father_of_prot_714289")]:
        args = outing(target, "walk")
        q = preview(cp, args)
        cp = act(cp, rev, "living_moment_decide", dict(args, offer_digest=q["offer_digest"]))["checkpoint"]
        thanks = dict(target_id=target, action="appreciate", evidence=None)
        cp = act(cp, rev+1, "relationship_interact", thanks)["checkpoint"]
    for rev in range(5, 8):
        cp = act(cp, rev, "play_planned_year", dict(plan_id="health_focus"))["checkpoint"]
    return cp


def world(cp):
    return Session.model_validate_json(json.loads(engine.unpack(cp))["active"]).world


def capture():
    cp = age_eight()
    for target in (PEER, "peer_2002_0"):
        for activity in ("park", "study"):
            q = preview(cp, outing(target, activity))
            if (q["response"], q["quoted_cents"], q["minutes"]) != ("accept", 0, 60):
                raise ValueError("parent reproduction drift")
    done = act(cp, 8, "living_moment_decide", dict(outing(PEER), offer_digest=OLD))["checkpoint"]
    if digest(done) != OLD_RESULT:
        raise ValueError("unexpected historical result")
    sys.stdout.write(done)


class OutingContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cp = age_eight()

    def test_terra(self):
        self.assertEqual(digest(self.cp), "8b4caca529983e7a262e6df122bb13a95df3146e3977fec865fc438ee03bb031")
        w = world(self.cp)
        for idx, target, name in [(12, PEER, "Dmitri Vega"), (16, "peer_2002_0", "Dmitri Bello")]:
            event, npc = w.event_log[idx], w.characters[target]
            self.assertEqual((event.involved, npc.name, event.year - npc.birth_year), ([target], name, 18))
            for activity in ("park", "study"):
                q = preview(self.cp, outing(target, activity))
                self.assertTrue(q["read_only"])
                self.assertNotIn("offer_digest", q)
                self.assertNotIn("response", q)
        for token in (OLD, "0"*64):
            args = dict(outing(PEER), offer_digest=token)
            self.assertEqual(act(self.cp, 8, "living_moment_decide", args, refuse=True), {"refused": True})

    def test_baseline_controls(self):
        for target, expected in [(MOTHER, "594a573f1003cbc200debf9e488ea68410c5fccc58dddfd2afa4cf3e872a6992"),
                                 (FRIEND, "50e0ce3b8b5980c11af6856407348bd5b6050bdbeaf29f50a91cb8b0cb4750bc")]:
            args = outing(target)
            q = preview(self.cp, args)
            self.assertEqual((q["response"], q["minutes"], q["quoted_cents"]), ("accept", 60, 0))
            decision = dict(args, offer_digest=q["offer_digest"])
            self.assertEqual(digest(act(self.cp, 8, "living_moment_decide", decision)["checkpoint"]), expected)
            self.assertNotIn("offer_digest", preview(self.cp, dict(args, mode="date")))

    def test_mentor_context(self):
        w = world(self.cp)
        edge = w.graph.get(w.protagonist_id, PEER)
        edge.trust = 100
        self.assertFalse(moments.outing_options(w, PEER)["modes"])
        MentorAgent._tag_mentor(w, PEER, w.current_year)
        self.assertEqual(moments.outing_options(w, PEER)["modes"], ["social"])
        self.assertIn("offer_digest", moments.preview(w, **outing(PEER, "study")))
        edge.history[-1]["year"] += 1
        self.assertFalse(moments.outing_options(w, PEER)["modes"])

    def test_reciprocity_and_transition(self):
        w = world(self.cp)
        w.current_year = 2011
        self.assertIn("social", moments.outing_options(w, FRIEND)["modes"])
        self.assertFalse(moments.outing_options(w, PEER)["modes"])
        w.current_year = 2013
        self.assertIn("social", moments.outing_options(w, PEER)["modes"])
        w.characters[PEER].death_year = 2013
        self.assertFalse(moments.outing_options(w, PEER)["modes"])
        del w.graph.edges[(FRIEND, w.protagonist_id)]
        self.assertFalse(moments.outing_options(w, FRIEND)["modes"])
        w.characters[FRIEND].birth_year = 1997
        self.assertFalse(moments.outing_options(w, FRIEND)["modes"])

    def test_adult_to_minor(self):
        w = world(self.cp)
        w.current_year = 2013
        w.characters[PEER].birth_year = 1998
        self.assertFalse(moments.outing_options(w, PEER)["modes"])


def verify_history(path):
    raw = Path(path).read_text()
    if digest(raw) != OLD_RESULT or engine.validate_portable(raw, 9)["revision"] != 9:
        raise ValueError("historical bytes changed")
    status = engine.inspect(raw, operation="living_moment_status")
    if status["recent"][-1]["participants"] != ["prot_714289", PEER]:
        raise ValueError("lost historical outing")
    if "offer_digest" in preview(raw, outing(PEER)):
        raise ValueError("past outing cannot grant future context")
    cp = act(raw, 9, "play_one_year", dict(choice_id="drift"))["checkpoint"]
    if world(cp).event_log[:len(world(raw).event_log)] != world(raw).event_log:
        raise ValueError("historical rewrite")
    print("PASS parent outing retained at r9, future offer blocked, unchanged event prefix at r10")


if __name__ == "__main__":
    if sys.argv[1:] == ["--capture-parent"]:
        capture()
    elif len(sys.argv) == 3 and sys.argv[1] == "--verify-parent":
        verify_history(sys.argv[2])
    else:
        unittest.main()
