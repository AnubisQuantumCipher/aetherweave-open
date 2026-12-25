"""Frozen v0.36.5 synthetic branches, including the unconfirmed choices."""
import unittest

from test_career_guide import action, adult
from test_outing_context import act, digest, engine, outing, preview, world

IRIS = "friend_0_of_prot_6162"
NOA = "friend_1_of_prot_6162"
ZARA = "peer_2007_1"


def work(minutes):
    steps = [action("work", "", minutes), dict(action("pay_bill", "utilities", 15), amount_cents=12000)]
    return dict(kind="everyday", parameters=dict(actions=steps, budget_cents=12000))


def plan(cp, args):
    return engine.inspect(cp, operation="preview_life_action", args=args)


class Continuity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.empty = adult(6162)
        cls.before = act(cls.empty, 14, "play_planned_year", dict(plan_id="career_push"))["checkpoint"]
        cls.offer = plan(cls.before, work(240))
        args = dict(work(240), offer_digest=cls.offer["offer_digest"])
        cls.result = act(cls.before, 15, "life_action_decide", args)
        cls.cp = cls.result["checkpoint"]

    def tearDown(self):
        self.assertEqual(digest(self.before), "a5c8a15d44bac334a900aee332ae9f822f782671fb2649bfdefa007f429471fa")
        self.assertEqual(digest(self.cp), "d29b2a13104d101a570974ea9401161920e29b05d2a27dc0844401f61704cdb6")

    def test_compound_plan(self):
        catalog = engine.inspect(self.before, operation="life_action_catalog")
        text = catalog["kinds"][0]["step_contract"]
        for term in ("480 minutes", "preview_living_moment", "own confirmation"):
            self.assertIn(term, text)
        self.assertIn("480 minutes", plan(self.before, work(480))["error"])
        mixed = work(240)
        mixed["parameters"]["actions"].append(action("walk", IRIS, 45))
        self.assertIn("preview_living_moment", plan(self.before, mixed)["error"])
        self.assertIn("No cash", self.offer["pay_timing"])
        self.assertEqual(self.offer["quoted_cents"], 12000)
        changed = dict(work(180), offer_digest=self.offer["offer_digest"])
        self.assertEqual(act(self.before, 15, "life_action_decide", changed, refuse=True), {"refused": True})
        card = self.result["card"]
        self.assertEqual((card["revision"], card["year"]), (16, 2014))
        self.assertEqual(card["life_action_receipt"]["impacts"],
                         dict(completed_steps=2, spent_cents=12000, minutes=255))
        self.assertEqual(world(self.cp).protagonist().finances.cents("liquid_savings"), 472320)
        self.assertEqual(world(self.cp).event_log[47].impacts["paid_cents"], 12000)
        current = engine.inspect(self.cp, operation="life_action_catalog")
        terms = current["kinds"][0]["availability"]["contracts"]
        self.assertEqual(terms["invoice_remaining_cents"]["utilities"], 0)

    def test_invalid_quote_is_not_a_refusal(self):
        for cp, cap, reason in ((self.cp, 1199, "spending cap"), (self.empty, 1200, "available savings"),
                                (self.empty, 0, "both")):
            q = preview(cp, dict(outing(NOA, "coffee"), budget_cents=cap))
            self.assertNotIn("offer_digest", q)
            self.assertNotIn("response", q)
            for part in ("$12.00", reason, "No invitation was sent"):
                self.assertIn(part, q["error"])
        hidden = preview(self.cp, outing("missing", "walk"))
        self.assertNotIn("missing", hidden["error"])
        self.assertNotIn("spending cap", hidden["error"])

    def record(self, person, activity, cap, response, expected):
        args = dict(outing(person, activity), budget_cents=cap)
        q = preview(self.cp, args)
        self.assertEqual((q["revision"], q["response"], q["quoted_cents"]), (16, response, cap))
        if response != "accept":
            self.assertEqual((q["predicted_spend_cents"], q["predicted_outing_minutes"]), (0, 0))
        result = act(self.cp, 16, "living_moment_decide", dict(args, offer_digest=q["offer_digest"]))
        self.assertEqual(digest(result["checkpoint"]), expected)
        card = result["card"]
        self.assertEqual((card["revision"], card["year"]), (17, 2014))
        self.assertEqual(card["moment_receipt"]["response"], response)
        self.assertEqual(world(result["checkpoint"]).protagonist().finances.cents("liquid_savings"), 472320)
        return q, result

    def test_recorded_decline(self):
        _, result = self.record(NOA, "coffee", 1200, "decline",
                                "257af15e02e38f6237d3c6209c01ec4bde877c11a382ca03adf1c04eba7a70ae")
        self.assertEqual(result["card"]["moment_receipt"]["phase"], "response")
        blocked = preview(result["checkpoint"], outing(NOA, "walk"))
        self.assertIn("response #50", blocked["error"])
        self.assertIn("No more outings", blocked["error"])
        self.assertNotIn("offer_digest", blocked)
        self.assertEqual(preview(result["checkpoint"], outing(IRIS, "walk"))["response"], "accept")

    def test_counteroffer_does_not_take_walk(self):
        q, result = self.record(ZARA, "museum", 3000, "alternative",
                                "c9aa147ae79b89bfc861f8ff20896738e4bc4e7fab550c88840a0911e9f5b34e")
        self.assertIn("Neither outing happens", q["note"])
        self.assertEqual(q["alternative_activities"], ["walk"])
        self.assertEqual(result["card"]["moment_receipt"]["phase"], "response")
        fresh = preview(result["checkpoint"], outing(ZARA, "walk"))
        self.assertEqual(fresh["response"], "accept")
        self.assertNotEqual(q["offer_digest"], fresh["offer_digest"])

    def test_refresh_after_write(self):
        args = outing(IRIS, "walk")
        old = preview(self.before, args)
        stale = dict(args, offer_digest=old["offer_digest"])
        self.assertEqual(act(self.cp, 16, "living_moment_decide", stale, refuse=True), {"refused": True})
        _, result = self.record(IRIS, "walk", 0, "accept",
                                "dec788dd1aebb8827cc69d9d06eb170ef09bc9129129310f3c5137b362d755dd")
        receipt = result["card"]["moment_receipt"]
        self.assertEqual((receipt["phase"], receipt["impacts"]["minutes"]), ("completed", 45))


if __name__ == "__main__":
    unittest.main()
