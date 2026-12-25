"""Synthetic careers only. No persistence outside the returned checkpoints."""
import unittest

from aetherweave.simulation import everyday_agency as agency
from test_outing_context import act, engine, world, digest


def adult(seed):
    cp = act(None, 0, "start_life", dict(seed=seed))["checkpoint"]
    for r in range(1, 14):
        cp = act(cp, r, "play_planned_year", dict(plan_id="health_focus"))["checkpoint"]
    return cp


def jobs(cp):
    x = engine.inspect(cp, operation="life_action_catalog", args={})
    return {j["id"]: j for j in x["kinds"][0]["availability"]["jobs"]}


def action(kind, subject, minutes):
    return dict(kind=kind, subject=subject, minutes=minutes, amount_cents=0)


def preview(cp, step, cap=0):
    args = dict(kind="everyday", parameters=dict(actions=[step], budget_cents=cap))
    return args, engine.inspect(cp, operation="preview_life_action", args=args)


def execute(cp, revision, step, cap=0):
    args, q = preview(cp, step, cap)
    result = act(cp, revision, "life_action_decide", dict(args, offer_digest=q["offer_digest"]))
    return result["checkpoint"], q["outcomes"][0]["impacts"]


class CareerPath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cp = adult(6162)

    def test_blocked_roles_are_not_all_license_gated(self):
        self.assertEqual(digest(self.cp), "96497ecfcdf6a9266fe63ba5130a6fe384c5e501505dfaa2022f51aafddf4ffe")
        rows = jobs(self.cp)
        self.assertEqual(len(rows), 25)
        self.assertTrue(all(j["blocker"] for j in rows.values()))
        licensed = {key for key, j in rows.items() if "No in-game license" in j["path"]}
        self.assertEqual(licensed, agency.LICENSE_REQUIRED)
        self.assertEqual(len(licensed), 12)
        self.assertIn("education_study", rows["accountant"]["path"])
        self.assertIn("research", rows["professor"]["path"])
        self.assertIn("school years 13/20", rows["professor"]["path"])
        self.assertEqual({k for k, j in rows.items() if j.get("preview_step")}, {"salesperson", "farmer"})
        for role in sorted(licensed):
            _, result = preview(self.cp, action("apply_job", role, 30))
            self.assertIn("license", result["error"])
            self.assertNotIn("offer_digest", result)

    def test_earned_eligibility_is_not_an_offer(self):
        for seed, accepted in ((1, True), (42, False), (6162, False)):
            cp = adult(seed)
            cash = world(cp).protagonist().finances.cents("liquid_savings")
            for rev in range(14, 22):
                row = jobs(cp)["salesperson"]
                self.assertIn(f"{22-rev} × 480", row["path"])
                self.assertEqual(row["preview_step"], action("practice", "negotiation", 480))
                cp, _ = execute(cp, rev, row["preview_step"])
            self.assertEqual(engine.validate_portable(cp, 22)["revision"], 22)
            row = jobs(cp)["salesperson"]
            self.assertIsNone(row["blocker"])
            self.assertEqual(row["preview_step"], action("apply_job", "salesperson", 30))
            cp, outcome = execute(cp, 22, row["preview_step"])
            self.assertEqual(outcome["accepted"], float(accepted))
            self.assertEqual(outcome["salary_quote_cents"], 4340000 if accepted else 0)
            self.assertEqual(world(cp).current_year, 2013)
            self.assertEqual(world(cp).protagonist().finances.cents("liquid_savings"), cash)
            self.assertNotIn("preview_step", jobs(cp)["salesperson"])

    def test_certificate_does_not_substitute_for_cooking(self):
        course = action("course", "kitchen", 480)
        self.assertIn("error", preview(self.cp, course, 2500)[1])
        cp, _ = execute(self.cp, 14, action("inventory_count_v1", "inventory", 120))
        cp, result = execute(cp, 15, course, 2500)
        self.assertEqual(result["certified"], 1)
        self.assertEqual(world(cp).protagonist().finances.cents("liquid_savings"), 60)
        self.assertIn("cooking", jobs(cp)["chef"]["blocker"])
        self.assertIn("error", preview(cp, action("apply_job", "chef", 30))[1])

    def test_capacity(self):
        w = world(self.cp)
        for key, limit in [("remaining_plans", 8), ("remaining_activity_minutes", 3869),
                           ("remaining_job_applications", 0), ("day_used_through", 357),
                           ("revision", 992)]:
            data = agency.status(w)
            if key == "day_used_through":
                data["contracts"][key] = limit
            elif key != "revision":
                data[key] = limit
            before = w.model_dump_json()
            agency.career_guide(w, limit if key == "revision" else 14, data)
            self.assertEqual(w.model_dump_json(), before)
            self.assertNotIn("preview_step", next(j for j in data["jobs"] if j["id"] == "salesperson"))

    def test_closed_school_window_and_full_ladder(self):
        w = world(self.cp)
        w.current_year += 10
        p = w.protagonist()
        for i in range(agency.MAX_SKILLS - len(p.skills_ladder)):
            key = "tracked_" + str(i)
            p.skills_ladder[key] = agency.SkillProgress(skill=key)
        data = agency.status(w)
        agency.career_guide(w, 24, data)
        rows = {row["id"]: row for row in data["jobs"]}
        self.assertIn("No higher education plan", rows["accountant"]["path"])
        self.assertIn("No free skill slot", rows["salesperson"]["path"])
        self.assertNotIn("preview_step", rows["salesperson"])

    def test_unsupported_skill_growth(self):
        p = world(self.cp).protagonist()
        entry = agency._skills()["negotiation"]
        for rate, ceiling in ((0., 10.), (.08, .5)):
            slot = agency.SkillProgress(skill="negotiation", learning_rate=rate, ceiling=ceiling)
            p.skills_ladder["negotiation"] = slot
            count, reason = agency._practice_count(p, "negotiation", 1., entry)
            self.assertIsNone(count)
            self.assertTrue(reason)


if __name__ == "__main__":
    unittest.main()
