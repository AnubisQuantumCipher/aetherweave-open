"""Exact natural succession. No installed profile or live checkpoint."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest

from aetherweave.simulation import life_journal
from history_pages import pack, unpack
from test_outing_context import act, digest, engine, world
import lifetime

FOUNDER = "prot_571005"
HEIR = "child_2033_0_prot_571005"


def read(cp, revision, index, year, **overrides):
    args = dict(revision=revision, protagonist_id=FOUNDER if revision == 82 else HEIR,
                actor_id=FOUNDER, event_year=year, event_index=index)
    args.update(overrides)
    return engine.inspect(cp, operation="recorded_event_evidence", args=args)


class ArchivedPosting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cp = card = None
        attempted = set()
        for revision in range(82):
            with redirect_stdout(StringIO()):
                action, args, _ = lifetime.choose(571005, cp, card, True, attempted)
            result = act(cp, revision, action, args)
            cp, card = result["checkpoint"], result["card"]
        cls.raw = cp
        cls.dead = pack(cp)
        cls.pending = act(cls.dead, 82, "continue_as_heir", dict(heir_id=HEIR))["checkpoint"]
        cls.cp = act(cls.pending, 83, "choose_legacy", dict(choice_id="share"))["checkpoint"]

    def test_frozen_succession(self):
        self.assertEqual(digest(self.raw), "a47252ca9b7f9544464b578e59acb5629dc48ef841e7a07926bc95cfe812d72b")
        self.assertEqual(digest(unpack(self.cp)), "797a5468fcae5a6736275c30d43e86fd2ebe89ab7ecca3aa43d0ab0016b0677c")
        prior = world(self.dead).event_log
        self.assertEqual(world(self.cp).event_log[:len(prior)], prior)
        original = read(self.dead, 82, 31, 2013)["event"]["recorded_posting"]
        self.assertTrue(original["current_protagonist"])
        self.assertEqual(original["amounts"], dict(minutes=60, spent_cents=2500, certified=0))
        for rev, cp in ((83, self.pending), (84, self.cp), (84, unpack(self.cp))):
            actual = read(cp, rev, 31, 2013)["event"]["recorded_posting"]
            self.assertEqual(actual, dict(original, current_protagonist=False))
        self.assertNotIn("recorded_posting", read(self.cp, 84, 32, 2013)["event"])

    def test_exact_postings(self):
        def amounts(i, year):
            posting = read(self.cp, 84, i, year)["event"]["recorded_posting"]
            self.assertEqual((posting["actor_id"], posting["event_index"], posting["year"]), (FOUNDER, i, year))
            self.assertFalse(posting["current_protagonist"])
            self.assertTrue(all(type(v) is int for v in posting["amounts"].values()))
            return posting["amounts"]

        self.assertEqual(amounts(28, 2013)["task_net_cents"], 2560)
        b = amounts(36, 2013)
        self.assertEqual((b["gross_cents"], b["tax_cents"]), (3038000, 607600))
        self.assertEqual((b["cash_before_cents"], b["cash_after_cents"]), (60, 189180))
        self.assertEqual((b["essential_cents"], b["discretionary_cents"]), (1800000, 441280))
        v3 = amounts(45, 2014)
        self.assertEqual(v3["rent_step_index"], 41)
        self.assertEqual(amounts(41, 2014)["spent_cents"], v3["prepaid_rent_cents"])
        self.assertEqual(v3["essential_cents"] + 120000, v3["full_essential_cents"])

    def test_heir_payment_does_not_reassign_founder(self):
        step = dict(kind="pay_bill", subject="communications", minutes=15, amount_cents=4500)
        args = dict(kind="everyday", parameters=dict(actions=[step], budget_cents=4500))
        q = engine.inspect(self.cp, operation="preview_life_action", args=args)
        result = act(self.cp, 84, "life_action_decide", dict(args, offer_digest=q["offer_digest"]))
        idx = result["card"]["life_action_receipt"]["event_index"] - 1
        current = read(result["checkpoint"], 85, idx, 2075, actor_id=HEIR)["event"]["recorded_posting"]
        self.assertTrue(current["current_protagonist"])
        self.assertEqual(current["amounts"], dict(minutes=15, spent_cents=4500))
        self.assertIn("error", read(result["checkpoint"], 85, idx, 2075))
        old = read(result["checkpoint"], 85, 31, 2013)["event"]["recorded_posting"]
        self.assertEqual((old["actor_id"], old["current_protagonist"]), (FOUNDER, False))

    def test_reject_mismatch_and_stale(self):
        for change in (dict(actor_id=HEIR), dict(protagonist_id=FOUNDER), dict(event_year=2014)):
            self.assertIn("error", read(self.cp, 84, 31, 2013, **change))
        self.assertIn("error", read(self.cp, 83, 31, 2013))
        old = engine.inspect(self.dead, operation="life_journal")["next_cursor"]
        self.assertIn("error", engine.inspect(self.cp, operation="life_journal", args=dict(cursor=old)))
        archive = json.loads(self.cp)
        archive["years"]["2013"].pop()
        with self.assertRaises(ValueError):
            unpack(json.dumps(archive, separators=(",", ":")))

    def test_no_inferred_or_invalid_amounts(self):
        def check(w, index):
            return life_journal.recorded_event_evidence(w, 84, 84, HEIR, index, w.event_log[index].year)["event"]

        w = world(self.cp)
        before = w.model_dump_json()
        self.assertNotIn("recorded_posting", check(w, 434))  # No actor on the inheritance text.
        self.assertIn("recorded_posting", check(w, 31))
        self.assertEqual(w.model_dump_json(), before)
        for i, field, value in ((31, "spent_cents", 2499), (36, "tax_cents", 607600.5),
                                (36, "cash_after_cents", 189181), (45, "rent_step_index", 31)):
            w = world(self.cp)
            w.event_log[i].impacts[field] = value
            with self.assertRaises(ValueError):
                check(w, i)
        w = world(self.cp)
        w.event_log.append(w.event_log[36].model_copy(deep=True))
        with self.assertRaises(ValueError):
            check(w, 36)
        w = world(self.cp)
        w.event_log[36].actor_id = HEIR
        self.assertNotIn("recorded_posting", check(w, 36))


if __name__ == "__main__":
    unittest.main()
