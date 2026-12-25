"""Disposable Shared headless controls. No network, storage or account required."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
import_paths = [str(ROOT / "integrations/sites/native/source"), str(ROOT / "integrations/chatgpt")]

original_paths = sys.path[:]
try:
    sys.path[:0] = [str(ROOT), *import_paths]
    import engine_case
    import headless_api as api
    from continuity import Session
    from decisions import DecisionRefused

    from aetherweave.simulation.ambient_life import INTERVAL
    from integrations.chatgpt import test_legacy as legacy_fixtures
finally:
    sys.path[:] = original_paths


@pytest.fixture(autouse=True)
def isolated_player():
    token = api.current.set(Session())
    try:
        yield
    finally:
        api.current.reset(token)


def snapshot():
    active, paused = api.current.get().payloads()
    return json.dumps(
        {"active": active, "paused": paused if api.current.get().paused else None},
        ensure_ascii=False,
        separators=(",", ":"),
    )


def balances():
    return api.current.get().world.protagonist().finances.money_cents.copy()


def test_walk_with_mother_once():
    api.start_life(1)
    before = snapshot()
    args = ("mother_of_prot_1", ["walk"], "social", 0)
    quote = api.preview_living_moment(*args)
    assert snapshot() == before
    assert quote["revision"] == 1 and quote["response"] == "accept"
    card = api.living_moment_decide(1, *args, quote["offer_digest"])
    assert (card["revision"], card["age"], card["year"]) == (2, 5, 2000)
    receipt = card["moment_receipt"]
    assert receipt["phase"] == "completed"
    assert receipt["impacts"]["spent_cents"] == quote["quoted_cents"] == 0
    assert receipt["impacts"]["minutes"] == quote["minutes"] == 45
    after = snapshot()
    with pytest.raises(DecisionRefused):
        api.living_moment_decide(1, *args, quote["offer_digest"])
    assert snapshot() == after


def confirm_once(kind, params, cost):
    before = snapshot()
    revision = api.current.get().revision
    cash = balances()["liquid_savings"]
    quote = api.preview_life_action(kind, params)
    assert snapshot() == before and quote["revision"] == revision
    assert quote["quoted_cents"] == cost
    args = (revision, kind, params, quote["offer_digest"])
    card = api.life_action_decide(*args)
    assert (card["revision"], card["year"]) == (revision + 1, quote["year"])
    receipt = card["life_action_receipt"]
    assert quote["offer_digest"] in receipt["tags"]
    assert receipt["impacts"]["spent_cents"] == cash - balances()["liquid_savings"] == cost
    after = snapshot()
    with pytest.raises(DecisionRefused):
        api.life_action_decide(*args)
    assert snapshot() == after
    return quote


def everyday(kind, subject="", amount=0):
    step = {"kind": kind, "subject": subject, "minutes": 60, "amount_cents": amount}
    quote = confirm_once("everyday", {"actions": [step], "budget_cents": amount}, amount)
    impacts = quote["outcomes"][0]["impacts"]
    assert api.current.get().world.event_log[-2].impacts == impacts
    return impacts


def test_ordinary_sales_education_trip_and_bill():
    api.start_life(1)
    for revision in range(1, 10):
        api.play_one_year(revision, "drift")
    api.play_planned_year(10, "learn:negotiation")
    for revision in range(11, 14):
        api.play_planned_year(revision, "practice:negotiation")
    salary = everyday("apply_job", "salesperson")["salary_quote_cents"]
    assert salary == 4_340_000
    assert everyday("work")["performance_delta"] > 0
    assert balances()["annual_income"] == balances()["liquid_savings"] == 0
    plan = api.year_plan()
    assert "education_study" in {p["id"] for p in plan["choices"]}
    journal_start = len(api.current.get().world.protagonist().finances._money_journal)
    card = api.play_planned_year(plan["revision"], "education_study")
    postings = api.current.get().world.protagonist().finances._money_journal[journal_start:]
    assert [r for r in postings if r[1] in {"annual_income", "liquid_savings"}] == [
        ("post", "annual_income", 0, 3_038_000, 0, 3_038_000),
        ("post", "liquid_savings", 0, 189_120, 0, 189_120),
    ]
    assert (card["age"], card["year"], card["revision"]) == (19, 2014, 17)
    assert balances()["annual_income"] == salary * 7 // 10 == 3_038_000
    assert balances()["liquid_savings"] == 189_120 and balances()["debt_principal"] == 0
    finances = card["year_summary"]["finances"]
    budget = finances["budget"]
    assert finances["cash_close_cents"] == budget["savings_cents"] == 189_120
    pay = finances["payroll"]
    assert pay["settlement_wage_cents"] == salary == finances["opening_annual_wage_cents"]
    assert pay["wage_reduction_cents"] == 1_302_000
    assert pay["after_tax_cents"] == 2_430_400
    assert pay["separate_tuition_debit_cents"] == 0
    assert pay["after_tax_cents"] == (
        budget["essential_cents"] + budget["discretionary_cents"] + budget["savings_cents"]
    )
    assert budget["gross_cents"] == 3_038_000
    assert budget["tax_cents"] == 607_600
    assert budget["essential_cents"] == 1_800_000
    assert budget["discretionary_cents"] == 441_280
    before = snapshot()
    trip = {
        "target_id": "prot_1",
        "mode": "solo",
        "scope": "international",
        "days": 3,
        "budget_cents": 100_000,
    }
    refusal = api.preview_life_action("journey", trip)
    assert refusal["response"] == "decline" and refusal["reason"] == "budget_exceeded"
    assert refusal["quoted_cents"] == 131_900
    assert snapshot() == before
    quote = confirm_once("journey", dict(trip, scope="domestic", days=2), 43_400)
    assert quote["response"] == "accept" and sum(quote["cost_breakdown"].values()) == 43_400
    assert everyday("pay_bill", "utilities", 12_000)["paid_cents"] == 12_000
    assert balances()["liquid_savings"] == 133_720
    assert engine_case.validate_portable(snapshot(), 19) == api.show_life_card()


def test_catch_up_limit_and_portable_continuation():
    api.start_life(1)
    original = api.current.get().world.model_dump_json()
    start = 1_800_000_000
    api.ambient_transition(1, "enable", start)
    before = snapshot()
    with pytest.raises(ValueError, match="No new ambient interval"):
        api.ambient_transition(2, "collect", start)
    assert snapshot() == before
    now = start + 7 * INTERVAL + 10
    card = api.ambient_transition(2, "collect", now)
    assert card["revision"] == 3 and card["year"] == 2000
    status = api.ambient_status()
    assert len(status["moments"]) == status["cursor"] == 4 and status["skipped"] == 3
    assert status["next_due"] == start + 8 * INTERVAL
    assert not api.ambient_status(after=4)["moments"]
    assert api.current.get().world.model_dump_json() == original
    exported = snapshot()
    with pytest.raises(ValueError, match="No new ambient interval"):
        api.ambient_transition(3, "collect", now)
    with pytest.raises(ValueError, match="invalid active life"):
        engine_case.validate_portable(exported, 2)
    assert snapshot() == exported
    assert engine_case.validate_portable(exported, 3) == api.show_life_card()
    args = {"revision": 3, "mode": "collect", "authoritative_now": status["next_due"]}
    job = {
        "job_id": "synthetic-recovery",
        "base_revision": 3,
        "checkpoint": exported,
        "checkpoint_sha256": hashlib.sha256(exported.encode()).hexdigest(),
        "action": "ambient_transition",
        "args": args,
    }
    with pytest.raises(ValueError, match="invalid checkpoint"):
        engine_case.apply({**job, "checkpoint": exported + " "})
    restored = engine_case.apply(job)
    assert snapshot() == exported
    assert api.ambient_transition(**args) == restored["card"]
    assert snapshot() == restored["checkpoint"]
    assert len(api.ambient_status(after=4)["moments"]) == 1


def test_continue_as_heir_and_resolve_once():
    world, children = legacy_fixtures.LegacyTest().fixture()
    for character in world.characters.values():
        character.finances.canonicalize()
        character.career.canonicalize_wage()
    api.current.set(Session(world=world, revision=1))
    before = snapshot()
    assert api.show_life_card()["stage"] == "ended"
    with pytest.raises(ValueError):
        api.continue_as_heir(1, world.protagonist_id)
    assert snapshot() == before
    heir, sibling = children
    card = api.continue_as_heir(1, heir.id)
    assert (card["revision"], card["year"]) == (2, world.current_year)
    assert api.current.get().world.protagonist_id == heir.id
    assert card["legacy"]["memory"]["title"] == "Family dinner"
    assert card["legacy"]["inherited_cents"] == 500_000
    cash = balances()["liquid_savings"]
    sibling_cash = sibling.finances.money_cents["liquid_savings"]
    card = api.choose_legacy(2, "share")
    assert (card["revision"], card["year"]) == (3, world.current_year)
    assert balances()["liquid_savings"] == cash - 50_000
    recipient = api.current.get().world.characters[sibling.id]
    assert recipient.finances.money_cents["liquid_savings"] == sibling_cash + 50_000
    after = snapshot()
    with pytest.raises(ValueError, match="current stage"):
        api.choose_legacy(3, "share")
    assert snapshot() == after
    assert engine_case.validate_portable(after, 3) == api.show_life_card()


@pytest.mark.parametrize(("year", "reason"), [(2000, "18+"), (2013, "Family members")])
def test_mother_is_never_offered_as_a_partner(year, reason):
    api.start_life(1)
    api.current.get().world.current_year = year
    target = "mother_of_prot_1"
    before = snapshot()
    for scene in (api.relationship_scene(target), api.inspect_contact(target)):
        assert reason in scene["proposal_blocker"]
        assert reason in scene["date_blocker"]
        assert scene["outing_options"]["modes"] == ["social"]
        if year == 2000:
            assert set(scene["outing_options"]["activities"]) == {"walk", "study", "park"}
        assert (scene["social_blocker"] is None) == (year == 2013)
    travel = api.life_action_catalog()["kinds"][1]["availability"]
    assert (travel["solo_blocker"] is None) == (year == 2013)
    with pytest.raises(DecisionRefused) as refusal:
        api.preview_life_action("proposal", {"target_id": target})
    assert str(refusal.value) == scene["proposal_blocker"]
    with pytest.raises(DecisionRefused):
        api.life_action_decide(1, "proposal", {"target_id": target}, "0" * 64)
    assert snapshot() == before


def studio_step(kind):
    return {"kind": kind, "subject": "ashford", "amount_cents": 0,
            "minutes": 90 if kind == "buy_title" else 120}


def studio_available():
    before = snapshot()
    view = api.life_action_catalog()
    assert snapshot() == before and view["revision"] == api.current.get().revision
    return next(row["availability"] for row in view["kinds"] if row["kind"] == "everyday")


@pytest.mark.parametrize("cash,limit", [(3_039_999, 3_040_001), (3_040_001, 3_039_999),
                                        (3_040_000, 3_040_000), (3_040_001, 3_040_001)])
def test_studio_comparison_boundaries(cash, limit):
    api.start_life(1)
    assert "studio_comparison" not in studio_available()
    for revision in range(1, 14):
        api.play_one_year(revision, "drift")
    # Only this synthetic fixture receives initial cash. All subsequent changes are player actions.
    api.current.get().world.protagonist().finances.set_cents("liquid_savings", cash)
    limit_step = {"kind": "set_limit", "subject": "", "minutes": 15, "amount_cents": limit}
    confirm_once("everyday", {"actions": [limit_step], "budget_cents": 0}, 0)
    comparison = studio_available()["studio_comparison"]
    assert comparison["limit_remaining_cents"] == limit
    buy, both, move = comparison["estimates"]
    assert buy["cost_cents"] == 3_000_000 and move["cost_cents"] == 40_000
    assert both["cost_cents"] == 3_040_000 and both["minutes"] == 210
    assert both["cash_gap_cents"] == max(0, 3_040_000 - cash)
    assert both["limit_gap_cents"] == max(0, 3_040_000 - limit)
    args = {"actions": [studio_step(k) for k in both["steps"]], "budget_cents": both["cost_cents"]}
    before = snapshot()
    if min(cash, limit) < 3_040_000:
        with pytest.raises(DecisionRefused, match="savings|annual limit"):
            api.preview_life_action("everyday", args)
        assert snapshot() == before
        return
    offer = api.preview_life_action("everyday", args)
    assert snapshot() == before and offer["quoted_cents"] == both["cost_cents"]
    with pytest.raises(DecisionRefused):
        api.life_action_decide(15, "everyday", dict(args, budget_cents=3_040_001), offer["offer_digest"])
    assert snapshot() == before
    confirm_once("everyday", args, both["cost_cents"])
    current = studio_available()
    assert current["contracts"]["occupied_studio"] == "ashford"
    assert "ashford" in current["contracts"]["titles_by_location_event"]
    assert current["studio_comparison"]["limit_remaining_cents"] == limit - 3_040_000
    assert current["studio_comparison"]["cash_cents"] == cash - 3_040_000
    assert engine_case.validate_portable(snapshot(), 16) == api.show_life_card()


def rental_params(kind="rent_room_v1", location="hometown"):
    rent = kind == "rent_room_v1"
    return {"actions": [{"kind": kind, "subject": location, "minutes": 30 if rent else 15,
                         "amount_cents": 0}], "budget_cents": 120_000 if rent else 0}


def renter(cash):
    api.start_life(1)
    for rev in range(1, 14):
        api.play_one_year(rev, "drift")
    api.current.get().world.protagonist().finances.set_cents("liquid_savings", cash)


def test_rental_refusals_and_exact_cash():
    api.start_life(1)
    assert "room_v1" not in studio_available()["contracts"]
    args = rental_params()
    with pytest.raises(DecisionRefused):
        api.preview_life_action("everyday", args)
    renter(119_999)
    before = snapshot()
    with pytest.raises(DecisionRefused):
        api.preview_life_action("everyday", args)
    assert snapshot() == before
    api.current.get().world.protagonist().finances.set_cents("liquid_savings", 120_000)
    before = snapshot()
    for bad in [rental_params(location="ashford"), dict(args, budget_cents=119_999),
                dict(args, actions=args["actions"] * 2), rental_params("leave_room_v1")]:
        with pytest.raises(DecisionRefused):
            api.preview_life_action("everyday", bad)
    offer = api.preview_life_action("everyday", args)
    for bad, token in [(args, "0" * 64), (dict(args, budget_cents=120_001), offer["offer_digest"])]:
        with pytest.raises(DecisionRefused):
            api.life_action_decide(14, "everyday", bad, token)
    assert snapshot() == before
    card = api.life_action_decide(14, "everyday", args, offer["offer_digest"])
    receipt = card["life_action_receipt"]["room_v1"]
    assert receipt == offer["room_v1"] and receipt["occupied"] and receipt["year"] == 2013
    assert receipt["cash_before_cents"] == 120_000 and receipt["cash_after_cents"] == 0
    assert balances()["liquid_savings"] == balances()["debt_principal"] == 0
    assert engine_case.validate_portable(snapshot(), 15) == api.show_life_card()
    after = snapshot()
    with pytest.raises(DecisionRefused):
        api.life_action_decide(14, "everyday", args, offer["offer_digest"])
    with pytest.raises(DecisionRefused):
        api.preview_life_action("everyday", args)
    assert snapshot() == after


@pytest.mark.parametrize("exit_early", [False, True])
def test_rent_settlement_once_and_expiry(exit_early):
    renter(360_000)
    initial = api.current.get().model_copy(deep=True)
    control = api.play_one_year(14, "drift")["year_summary"]["finances"]
    api.current.set(initial)
    offer = confirm_once("everyday", rental_params(), 120_000)
    if exit_early:
        confirm_once("everyday", rental_params("leave_room_v1"), 0)
        assert not studio_available()["contracts"]["room_v1"]["occupied"]
        with pytest.raises(DecisionRefused):
            api.preview_life_action("everyday", rental_params())
    card = api.play_one_year(api.current.get().revision, "drift")
    actual = card["year_summary"]["finances"]
    b = actual["budget"]
    assert b["prepaid_rent_cents"] == 120_000 and b["essential_cents"] == 1_680_000
    assert b["full_essential_cents"] == b["essential_cents"] + b["prepaid_rent_cents"]
    assert b["rent_step_index"] == offer["room_v1"]["step_index"]
    assert b["discretionary_cents"] == control["budget"]["discretionary_cents"]
    assert actual["cash_close_cents"] == control["cash_close_cents"]
    assert not studio_available()["contracts"]["room_v1"]["occupied"]
    assert engine_case.validate_portable(snapshot(), card["revision"]) == api.show_life_card()
    renewal = confirm_once("everyday", rental_params(), 120_000)
    assert renewal["room_v1"]["year"] == 2014
    assert renewal["room_v1"]["step_index"] > b["event_index"]


def test_room_final_day_cap_and_corrupt_checkpoint():
    renter(300_000)
    params = rental_params()
    params["actions"][0]["day"] = 365
    initial = api.current.get().model_copy(deep=True)
    limit = {"kind": "set_limit", "subject": "", "amount_cents": 119_999, "minutes": 15}
    confirm_once("everyday", {"actions": [limit], "budget_cents": 0}, 0)
    with pytest.raises(DecisionRefused):
        api.preview_life_action("everyday", params)
    api.current.set(initial)
    confirm_once("everyday", params, 120_000)
    with pytest.raises(DecisionRefused):
        api.preview_life_action("everyday", rental_params("leave_room_v1"))
    b = api.play_planned_year(15, "health_focus")["year_summary"]["finances"]["budget"]
    assert b["prepaid_rent_cents"] == 120_000
    good = snapshot()
    for field in ("rent_step_index", "prepaid_rent_cents", "full_essential_cents", "essential_cents"):
        envelope = json.loads(good)
        active = json.loads(envelope["active"])
        active["world"]["event_log"][b["event_index"]]["impacts"][field] += 1
        envelope["active"] = json.dumps(active)
        with pytest.raises(ValueError):
            engine_case.validate_portable(json.dumps(envelope), 16)
    assert snapshot() == good
    following = api.play_one_year(16, "drift")["year_summary"]["finances"]["budget"]
    assert "prepaid_rent_cents" not in following


def test_room_does_not_transfer_at_death():
    from aetherweave.models.location import Location
    world, children = legacy_fixtures.LegacyTest().fixture()
    for person in world.characters.values():
        person.finances.canonicalize()
        person.career.canonicalize_wage()
    world.protagonist().death_year = None
    world.locations["hometown"] = Location(id="hometown", name="Hometown")
    world.schema_version = 2
    api.current.set(Session(world=world, revision=1))
    confirm_once("everyday", rental_params(location=world.protagonist().location_id), 120_000)
    api.current.get().world.protagonist().death_year = world.current_year
    assert not studio_available()["contracts"]["room_v1"]["occupied"]
    api.continue_as_heir(2, children[0].id)
    api.choose_legacy(3, "keep")
    room = studio_available()["contracts"]["room_v1"]
    assert not room["occupied"] and room["step_index"] is None
    assert engine_case.validate_portable(snapshot(), 4) == api.show_life_card()


@pytest.mark.asyncio
async def test_room_two_stdio_clients_one_booking(tmp_path):
    import asyncio

    from integrations.chatgpt.test_continuity import client

    path = tmp_path / "rental.sqlite"
    async with client(path) as a, client(path) as b:
        await a("start_life", seed=1)
        for rev in range(1, 16):
            await a("play_one_year", revision=rev, choice_id="drift")
        args = {"kind": "everyday", "parameters": rental_params()}
        offer = await a("preview_life_action", **args)
        assert offer == await b("preview_life_action", **args)
        write = {**args, "revision": 16, "offer_digest": offer["offer_digest"]}
        results = await asyncio.gather(a("life_action_decide", **write),
                                       b("life_action_decide", **write), return_exceptions=True)
        assert sum(isinstance(r, AssertionError) for r in results) == 1
        result, = [r for r in results if isinstance(r, dict)]
        assert result["revision"] == 17 and result["life_action_receipt"]["room_v1"] == offer["room_v1"]
    async with client(path) as reopened:
        await reopened("life_action_decide", error=True, **write)
        view = await reopened("life_action_catalog")
        room = view["kinds"][0]["availability"]["contracts"]["room_v1"]
        assert view["revision"] == 17 and room["occupied"]
        assert room["cash_cents"] == offer["room_v1"]["cash_before_cents"] - 120_000


@pytest.mark.parametrize("trap", [True, False])
def test_room_posting_fault_does_not_commit(monkeypatch, trap):
    from aetherweave import authority

    renter(120_000)
    args = rental_params()
    quote = api.preview_life_action("everyday", args)
    before = snapshot()
    original = authority.money_post

    def faulty_post(old, credit, debit):
        result = original(old, credit, debit)
        if debit == 120_000:
            if trap:
                raise RuntimeError("Synthetic posting failure")
            return result + 1
        return result

    monkeypatch.setattr(authority, "money_post", faulty_post)
    with pytest.raises((DecisionRefused, RuntimeError), match="posting|Synthetic"):
        api.life_action_decide(14, "everyday", args, quote["offer_digest"])
    assert snapshot() == before


def test_room_and_studio_occupancy_exclude_each_other():
    renter(4_000_000)
    confirm_once("everyday", rental_params(), 120_000)
    title = {"actions": [studio_step("buy_title")], "budget_cents": 3_000_000}
    confirm_once("everyday", title, 3_000_000)
    move = {"actions": [studio_step("move_home")], "budget_cents": 40_000}
    before = snapshot()
    with pytest.raises(DecisionRefused, match="Leave"):
        api.preview_life_action("everyday", move)
    assert snapshot() == before
    confirm_once("everyday", rental_params("leave_room_v1"), 0)
    confirm_once("everyday", move, 40_000)
    api.play_one_year(18, "drift")
    assert studio_available()["contracts"]["occupied_studio"] == "ashford"
    with pytest.raises(DecisionRefused, match="occupied studio"):
        api.preview_life_action("everyday", rental_params(location="ashford"))


def test_prepaid_course_is_distinct_from_study_reduction_and_room_offset():
    renter(240_000)
    step = {"kind": "course", "subject": "kitchen", "minutes": 60, "amount_cents": 0}
    confirm_once("everyday", {"actions": [step, step], "budget_cents": 5_000}, 5_000)
    confirm_once("everyday", rental_params(), 120_000)
    before = snapshot()
    assert balances()["liquid_savings"] == 115_000
    f = api.play_planned_year(16, "education_study")["year_summary"]["finances"]
    assert f["cash_open_cents"] == 115_000
    assert f["payroll"]["separate_tuition_debit_cents"] == 0
    assert f["payroll"]["study_pay_percent"] == 70
    fees = f["prior_vocational_fees"]
    assert fees["paid_cents"] == 5_000 and len(set(fees["step_indices"])) == 2
    entries = json.loads(json.loads(before)["active"])["world"]["event_log"]
    for i in fees["step_indices"]:
        assert entries[i]["impacts"]["spent_cents"] == 2_500
        assert json.loads(entries[i]["tags"][4])["kind"] == "course"
    b = f["budget"]
    assert b["prepaid_rent_cents"] == 120_000
    assert f["cash_close_cents"] == (
        f["cash_open_cents"] + b["savings_cents"] - b["draw_cents"] + f["other_cash_change_cents"]
    )
    committed = snapshot()
    with pytest.raises(DecisionRefused, match="REVISION_CONFLICT"):
        api.play_planned_year(16, "education_study")
    assert snapshot() == committed
    assert "prior_vocational_fees" not in api.play_one_year(17, "drift")["year_summary"]["finances"]


COUNT = "inventory_count_v1"


def count_args():
    return {"actions": [{"kind": COUNT, "subject": "inventory", "minutes": 120, "amount_cents": 0}],
            "budget_cents": 0}


def count_once():
    before = snapshot()
    rev = api.current.get().revision
    cash = balances()
    q = api.preview_life_action("everyday", count_args())
    assert not q[COUNT]["settled"] and q["quoted_cents"] == 0 and before == snapshot()
    args = (rev, "everyday", count_args(), q["offer_digest"])
    card = api.life_action_decide(*args)
    paid = card["life_action_receipt"][COUNT]
    assert paid == dict(q[COUNT], settled=True)
    assert paid["step_index"] == card["life_action_receipt"]["event_index"] - 1
    assert paid["actor_id"] == api.current.get().world.protagonist_id
    assert paid["year"] == card["year"] == q["year"] and paid["minutes"] == 120
    assert paid["task_gross_cents"] == 3200 and paid["withheld_cents"] == 640
    assert paid["task_net_cents"] == paid["cash_after_cents"] - paid["cash_before_cents"] == 2560
    assert paid["annual_task_residual_cents"] == paid["salary_advance_cents"] == 0
    assert balances() == dict(cash, liquid_savings=cash["liquid_savings"] + 2560)
    after = snapshot()
    with pytest.raises(DecisionRefused, match="REVISION_CONFLICT"):
        api.life_action_decide(*args)
    with pytest.raises(DecisionRefused, match="already paid"):
        api.preview_life_action("everyday", count_args())
    assert after == snapshot()
    return paid


def test_eight_hours_then_inventory_course_and_annual_salary():
    api.start_life(1)
    for revision in range(1, 10):
        api.play_one_year(revision, "drift")
    api.play_planned_year(10, "learn:negotiation")
    for revision in range(11, 14):
        api.play_planned_year(revision, "practice:negotiation")
    assert everyday("apply_job", "salesperson")["salary_quote_cents"] == 4_340_000
    work = {"kind": "work", "subject": "", "minutes": 480, "amount_cents": 0}
    q = confirm_once("everyday", {"actions": [work], "budget_cents": 0}, 0)
    assert "No cash" in q["pay_timing"] and balances()["liquid_savings"] == 0
    course = {"actions": [dict(work, kind="course", subject="kitchen", minutes=60)], "budget_cents": 2500}
    before = snapshot()
    with pytest.raises(DecisionRefused):
        api.preview_life_action("everyday", course)
    assert snapshot() == before
    paid = count_once()
    assert engine_case.validate_portable(snapshot(), 17) == api.show_life_card()
    api.current.set(Session.model_validate_json(json.loads(snapshot())["active"]))
    assert studio_available()["kind_blockers"][COUNT]
    confirm_once("everyday", course, 2500)
    assert balances()["liquid_savings"] == 60
    f = api.play_planned_year(18, "education_study")["year_summary"]["finances"]
    assert f["cash_open_cents"] == 60 and f["cash_close_cents"] == 189_180
    assert f["prior_vocational_fees"]["paid_cents"] == 2500
    assert f[COUNT]["step_index"] == paid["step_index"]
    assert f["budget"]["gross_cents"] == 3_038_000 and f["budget"]["tax_cents"] == 607_600
    assert f[COUNT]["combined_net_earnings_cents"] == 2_430_400 + 2560
    assert f[COUNT]["annual_wage_net_cents"] == f["payroll"]["after_tax_cents"]
    assert not studio_available()["kind_blockers"][COUNT]
    assert COUNT not in api.play_one_year(19, "drift")["year_summary"]["finances"]


def test_inventory_refusals_caps_and_bad_evidence():
    from aetherweave.models.money import MAX_CENTS

    api.start_life(1)
    with pytest.raises(DecisionRefused):
        api.preview_life_action("everyday", count_args())
    renter(MAX_CENTS - 2559)
    with pytest.raises(DecisionRefused, match="cash limit"):
        api.preview_life_action("everyday", count_args())
    api.current.get().world.protagonist().finances.set_cents("liquid_savings", MAX_CENTS - 2560)
    before = snapshot()
    step = count_args()["actions"][0]
    for actions in ([step, step], [dict(step, minutes=119)], [dict(step, amount_cents=1)],
                    [dict(step, subject="other")], [dict(step, minutes=True)]):
        with pytest.raises(DecisionRefused):
            api.preview_life_action("everyday", {"actions": actions, "budget_cents": 0})
    with pytest.raises(DecisionRefused):
        api.life_action_decide(14, "everyday", count_args(), "0" * 64)
    assert before == snapshot()
    paid = count_once()
    assert balances()["liquid_savings"] == MAX_CENTS
    for key in ("task_gross_cents", "withheld_cents", "task_net_cents"):
        envelope = json.loads(snapshot())
        active = json.loads(envelope["active"])
        active["world"]["event_log"][paid["step_index"]]["impacts"][key] += 1
        envelope["active"] = json.dumps(active)
        with pytest.raises(ValueError):
            engine_case.validate_portable(json.dumps(envelope), 15)


def test_inventory_fault_aborts_and_stale_offer_cannot_pay(monkeypatch):
    from aetherweave import authority

    renter(0)
    q = api.preview_life_action("everyday", count_args())
    before = snapshot()
    original = authority.money_post

    def faulty(old, credit, debit):
        return original(old, credit, debit) + int(credit == 2560)

    with monkeypatch.context() as m:
        m.setattr(authority, "money_post", faulty)
        with pytest.raises(DecisionRefused, match="posting|reconcile"):
            api.life_action_decide(14, "everyday", count_args(), q["offer_digest"])
    assert before == snapshot()
    everyday("rest")
    after = snapshot()
    with pytest.raises(DecisionRefused):
        api.life_action_decide(15, "everyday", count_args(), q["offer_digest"])
    assert after == snapshot()


def test_inventory_after_rent_and_course():
    renter(122_500)
    confirm_once("everyday", rental_params(), 120_000)
    course = {"kind": "course", "subject": "kitchen", "minutes": 60, "amount_cents": 0}
    confirm_once("everyday", {"actions": [course], "budget_cents": 2500}, 2500)
    assert count_once()["cash_before_cents"] == 0
    f = api.play_planned_year(17, "education_study")["year_summary"]["finances"]
    assert f["cash_open_cents"] == 2560 and f["prior_vocational_fees"]["paid_cents"] == 2500
    assert f["budget"]["prepaid_rent_cents"] == 120_000
    assert f[COUNT]["combined_net_earnings_cents"] == f["payroll"]["after_tax_cents"] + 2560


@pytest.mark.parametrize("wage,sick,attended,gross", [
    (0, False, False, 0), (2_700_000, False, False, 2_700_000),
    (2_700_000, True, True, 945_000), (2_700_000, True, False, 1_350_000),
])
def test_inventory_settlement_uses_current_job_only(wage, sick, attended, gross):
    from random import Random

    from aetherweave.agents.finances_agent import FinancesAgent
    from aetherweave.models import Condition, Occupation
    from aetherweave.simulation.life_journal import _year_finances

    renter(0)
    actor = api.current.get().world.protagonist()
    actor.career.current_occupation = Occupation(title="Salesperson", sector="service", income=43400,
                                                 income_unit="usd", income_cents=4_340_000)
    count_once()
    before = api.current.get().world
    after = before.model_copy(deep=True)
    p = after.protagonist()
    p.career.current_occupation = (Occupation(title="Clerk", sector="service", income=wage / 100,
                                              income_unit="usd", income_cents=wage) if wage else None)
    if sick:
        p.health.chronic_conditions.append(Condition(name="cancer", severity=1.0, onset_year=before.current_year))
    after._adult_study_attended = attended
    after.event_log.extend(FinancesAgent().tick(after, before.current_year, lambda _: Random(1)))
    after.current_year += 1
    f = _year_finances(before, after, len(before.event_log))
    assert f["budget"]["gross_cents"] == gross
    assert f["budget"]["tax_cents"] == gross // 5
    assert f[COUNT]["combined_net_earnings_cents"] == gross - gross // 5 + 2560
    assert f["budget"]["cash_before_cents"] == 2560


def test_inventory_death_no_second_payment_or_inherited_job():
    from aetherweave.models.location import Location
    from aetherweave.simulation.life_journal import _year_finances

    world, children = legacy_fixtures.LegacyTest().fixture()
    for person in world.characters.values():
        person.finances.canonicalize()
        person.career.canonicalize_wage()
    world.protagonist().death_year = None
    world.locations["hometown"] = Location(id="hometown", name="Hometown")
    world.schema_version = 2
    api.current.set(Session(world=world, revision=1))
    paid = count_once()
    current = api.current.get().world
    before = current.model_copy(deep=True)
    current.protagonist().death_year = current.current_year
    f = _year_finances(before, current, len(before.event_log))
    assert f["budget"] is None and f[COUNT]["annual_wage_net_cents"] is None
    assert f["cash_close_cents"] == paid["cash_after_cents"]
    with pytest.raises(DecisionRefused):
        api.preview_life_action("everyday", count_args())
    api.continue_as_heir(2, children[0].id)
    api.choose_legacy(3, "keep")
    assert not studio_available()["kind_blockers"][COUNT]
    heir = count_once()
    assert heir["actor_id"] != paid["actor_id"] and heir["step_index"] > paid["step_index"]
    assert engine_case.validate_portable(snapshot(), 5) == api.show_life_card()


def test_caregiver_topics_survive_reopen_without_transferring_to_heir():
    from aetherweave.simulation import living_relationships

    api.start_life(3)
    for rev in range(1, 8):
        api.play_one_year(rev, "drift")
    topic = "Can we talk about your coaching and the bullying at school?"
    target = "father_of_prot_3"
    raw = snapshot()
    direct = engine_case.inspect(raw, target, "Dad, " + topic)
    brief = api.inspect_contact(target, topic)
    assert direct["topic_evidence"] == brief["topic_evidence"]
    assert [(r["event_index"], r["year"]) for r in brief["topic_evidence"]] == [(4, 2004), (3, 2002)]
    assert "neither a causal link" in brief["spoken_summary"]
    assert api.preview_living_moment(**brief["topic_preview"]["args"])["quoted_cents"] == 0
    assert snapshot() == raw and engine_case.validate_portable(raw, 8) == api.show_life_card()

    world, children = legacy_fixtures.LegacyTest().fixture()
    for person in world.characters.values():
        person.finances.canonicalize()
        person.career.canonicalize_wage()
    world.schema_version = 2
    child = children[0]
    # Deliberate name and age collision with a plausible childhood entry before handoff.
    child.name = "Alex Rivera"
    old = api.current.get().world.event_log[4].model_copy(deep=True)
    old.year = child.birth_year + 8
    world.event_log.append(old)
    api.current.set(Session(world=world, revision=1))
    parent = world.protagonist_id
    api.continue_as_heir(1, child.id)
    for revision in (2, 3):
        if revision == 3:
            api.choose_legacy(2, "keep")
        heir = api.current.get().world
        before = snapshot()
        assert heir.protagonist_id == child.id
        for query in (topic, "bullying"):
            assert living_relationships.scene(heir, parent, query)["topic_context"] is None
        assert snapshot() == before


def test_decline_across_restart_and_free_relationship_development():
    api.start_life(1)
    for rev in range(1, 14):
        api.play_one_year(rev, "drift")
    target = "peer_2002_0"
    args = (target, ["walk"], "social", 0)
    before = snapshot()
    quote = api.preview_living_moment(*args)
    assert quote["response"] == "decline" and "trust is low" in quote["feedback"]
    assert api.preview_living_moment(*args) == quote and snapshot() == before
    assert not api.inspect_contact(target).get("outing_boundary")
    with pytest.raises(DecisionRefused):
        api.living_moment_decide(14, *args, "0" * 64)
    assert snapshot() == before
    cash = balances()
    card = api.living_moment_decide(14, *args, quote["offer_digest"])
    index = card["moment_receipt"]["event_index"]
    assert card["revision"] == 15 and card["age"] == 18 and balances() == cash
    cp = snapshot()
    assert engine_case.validate_portable(cp, 15)["age"] == 18
    api.current.set(Session.model_validate_json(json.loads(cp)["active"]))
    view = api.inspect_contact(target)
    assert view["outing_boundary"]["event_index"] == index
    assert f"response #{index}" in view["spoken_summary"]
    assert view["outing_options"]["modes"] == []
    assert [c["id"] for c in view["choices"] if c["id"] != "gift_support"] == ["appreciate"]
    with pytest.raises(DecisionRefused):
        api.living_moment_decide(15, *args, quote["offer_digest"])
    with pytest.raises(DecisionRefused):
        api.relationship_interact(15, target, "apologize", index)
    assert snapshot() == cp
    result = api.relationship_interact(15, target, "appreciate")
    receipt = result["relationship_receipt"]
    assert receipt["impacts"]["trust_delta"] == 1 and receipt["event_index"] == index + 1
    assert result["age"] == 18 and result["revision"] == 16 and balances() == cash
    saved = snapshot()
    for rev in (15, 16):
        with pytest.raises(DecisionRefused):
            api.relationship_interact(rev, target, "appreciate")
    assert snapshot() == saved and api.relationship_scene(target)["outing_boundary"]
    api.play_one_year(16, "drift")
    promise = api.relationship_interact(17, target, "make_promise")["relationship_receipt"]
    api.play_one_year(18, "drift")
    assert api.preview_living_moment(*args)["response"] == "decline"
    saved = snapshot()
    with pytest.raises(DecisionRefused):
        api.relationship_interact(19, target, "keep_promise", promise["event_index"])
    assert snapshot() == saved
    closed = api.relationship_interact(19, target, "close_promise", promise["event_index"])
    assert closed["relationship_receipt"]["impacts"] == {"trust_delta": 0, "affection_delta": 0}
    api.play_one_year(20, "drift")
    saved = snapshot()
    assert api.preview_living_moment(*args)["response"] == "decline"
    assert snapshot() == saved and engine_case.validate_portable(saved, 21)["age"] == 21


def test_refuse_extra_effect_during_relationship_settlement(monkeypatch):
    import decisions

    api.start_life(1)
    before = snapshot()
    original = decisions._WRITERS["relationship_interact"]

    def altered(state, *args, **kwargs):
        result = original(state, *args, **kwargs)
        state.world.event_log[-1].impacts["trust_delta"] = 42.0
        return result

    monkeypatch.setitem(decisions._WRITERS, "relationship_interact", altered)
    with pytest.raises(ValueError, match="Relationship settlement"):
        api.relationship_interact(1, "mother_of_prot_1", "appreciate")
    assert snapshot() == before


def test_unconfirmed_coffee_is_separate_from_free_contact():
    from aetherweave.simulation.engine import create_initial_world

    world = create_initial_world(42, canonical_money=True)
    world.current_year = 2014
    friend = "friend_1_of_prot_42"
    assert world.current_year - world.characters[friend].birth_year == 19
    world.graph.get(friend, world.protagonist_id).trust = 23.0
    world.protagonist().finances.post("liquid_savings", credit=1200)
    api.current.set(Session(world=world, revision=17))
    assert api.show_life_card()["age"] == 19
    before = snapshot()
    args = (friend, ["coffee"], "social", 1200)
    quote = api.preview_living_moment(*args)
    assert quote["quoted_cents"] == 1200 and quote["response"] == "decline"
    assert "trust is low" in quote["feedback"] and not quote["alternative_activities"]
    assert quote["predicted_spend_cents"] == quote["predicted_outing_minutes"] == 0
    option = quote["contact_option"]
    assert option["tool"] == "inspect_contact" and option["target_id"] == friend
    scene = api.inspect_contact(friend)
    assert option["choice"] in scene["choices"] and option["choice"]["id"] == "appreciate"
    assert "outing_boundary" not in scene and snapshot() == before
    # Leave the coffee preview unconfirmed. A separate choice needs explicit authorization.
    cash = balances()
    card = api.relationship_interact(17, friend, "appreciate")
    assert card["revision"] == 18 and card["age"] == 19 and balances() == cash
    assert card["relationship_receipt"]["impacts"]["trust_delta"] == 1
    assert not api.living_moment_status()["recent"]
    saved = snapshot()
    assert "contact_option" not in api.preview_living_moment(*args)
    assert snapshot() == saved and engine_case.validate_portable(saved, 18)["age"] == 19


def test_pending_keep_needs_exact_outing_and_recovers_once():
    api.start_life(42)
    target = "mother_of_prot_42"
    proof = api.relationship_interact(1, target, "make_promise")["relationship_receipt"]["event_index"]
    api.play_one_year(2, "drift")
    cp = snapshot()
    args = dict(target_id=target, action="keep_promise", evidence=proof, revision=3)
    old_job = dict(action="relationship_interact", args=args, base_revision=3, job_id="1"*64,
                   checkpoint=cp, checkpoint_sha256=hashlib.sha256(cp.encode()).hexdigest())
    assert engine_case.apply(old_job, report_refusal=True) == {"refused": True}
    assert snapshot() == cp
    walk = (target, ["walk"], "social", 0)
    quote = api.preview_living_moment(*walk)
    assert quote["response"] == "accept"
    with pytest.raises(DecisionRefused):
        api.relationship_interact(**args)
    assert snapshot() == cp
    done = api.living_moment_decide(3, *walk, quote["offer_digest"])["moment_receipt"]
    cp = snapshot()
    api.current.set(Session.model_validate_json(json.loads(cp)["active"]))
    assert engine_case.validate_portable(cp, 4)["revision"] == 4
    with pytest.raises(DecisionRefused):
        api.relationship_interact(**args)
    receipt = api.relationship_interact(**dict(args, revision=4))["relationship_receipt"]
    assert receipt["cause_id"] == proof and receipt["impacts"]["social_completion_index"] == done["event_index"]
    assert receipt["impacts"]["trust_delta"] == 8 and receipt["event_index"] == done["event_index"] + 1
    cp = snapshot()
    assert engine_case.validate_portable(cp, 5)["revision"] == 5
    assert len([r for r in api.living_moment_status()["recent"] if "minutes" in r["impacts"]]) == 1
    with pytest.raises(DecisionRefused):
        api.relationship_interact(**dict(args, revision=5))
    assert snapshot() == cp


@pytest.mark.parametrize("planned", [True, False])
def test_same_year_family_focus_respects_refusal_and_reopens_safely(planned):
    api.start_life(2)
    for rev in range(1, 14):
        api.play_one_year(rev, "drift")
    n = "mother_of_prot_2"
    args = (n, ["walk"], "social", 0)
    q = api.preview_living_moment(*args)
    assert q["response"] == "decline"
    answer = api.living_moment_decide(14, *args, q["offer_digest"])["moment_receipt"]
    cp = snapshot()
    api.current.set(Session.model_validate_json(json.loads(cp)["active"]))
    assert "bond:" + n not in {c["id"] for c in api.year_plan()["choices"]}
    with pytest.raises(DecisionRefused):
        api.play_planned_year(15, "bond:" + n)
    old = dict(action="play_planned_year", args=dict(revision=15, plan_id="bond:" + n),
               base_revision=15, job_id="1"*64, checkpoint=cp,
               checkpoint_sha256=hashlib.sha256(cp.encode()).hexdigest())
    assert engine_case.apply(old, report_refusal=True) == {"refused": True}
    assert snapshot() == cp
    card = api.play_planned_year(15, "family_time") if planned else api.play_one_year(15, "family")
    info = card["year_summary"]["participation"]
    assert card["revision"] == 16 and info["year"] == 2013
    w = api.current.get().world
    row = next(c for c in info["contacts"] if c["target_id"] == n)
    assert row["status"] == "prior_refusal" and row["response_index"] == answer["event_index"]
    assert w.event_log[row["response_index"]].actor_id == n
    event = w.event_log[info["event_index"]]
    assert n not in event.involved and f"response #{row['response_index']}." in event.description
    assert not any("annual_contact" in m.tags and f"event_index:{info['event_index']}" in m.tags
                   for m in w.characters[n].memories)
    assert not any(h.get("year") == 2013 and h.get("kind") == "annual_contact"
                   for h in w.graph.get(n, w.protagonist_id).history)
    saved = snapshot()
    with pytest.raises(DecisionRefused):
        api.play_planned_year(15, "family_time")
    assert snapshot() == saved and engine_case.validate_portable(saved, 16)["year"] == 2014


def test_group_protects_one_boundary_without_silencing_everyone():
    api.start_life(42)
    n = "mother_of_prot_42"
    w = api.current.get().world
    w.graph.get(n, w.protagonist_id).trust = 24
    args = (n, ["walk"], "social", 0)
    q = api.preview_living_moment(*args)
    assert q["response"] == "decline"
    api.living_moment_decide(1, *args, q["offer_digest"])
    # A separately chosen action now brings trust to 25. The prior refusal still governs.
    api.relationship_interact(2, n, "appreciate")
    assert api.inspect_contact(n)["trust"] == 25
    offered = {c["id"] for c in api.year_plan()["choices"]}
    assert "bond:" + n not in offered and "bond:sibling_0_of_prot_42" in offered
    card = api.play_planned_year(3, "family_time")
    info = card["year_summary"]["participation"]
    w = api.current.get().world
    event = w.event_log[info["event_index"]]
    assert "father_of_prot_42" in event.involved and n not in event.involved
    assert event.involved == [r["target_id"] for r in info["contacts"] if r["status"] == "participates"]
    assert not api.relationship_scene(n).get("outing_boundary")


def test_targeted_annual_participation_rejects_forged_actor_list(monkeypatch):
    import decisions

    api.start_life(42)
    raw = snapshot()
    writer = decisions._WRITERS["play_planned_year"]

    def altered(state, *args, **kwargs):
        card = writer(state, *args, **kwargs)
        idx = card["plan_receipt"]["path_evidence"]["event_index"]
        state.world.event_log[idx].involved.append("father_of_prot_42")
        return card

    monkeypatch.setitem(decisions._WRITERS, "play_planned_year", altered)
    with pytest.raises(ValueError, match="Annual participation"):
        api.play_planned_year(1, "bond:mother_of_prot_42")
    assert snapshot() == raw


def test_targeted_annual_time_has_independent_receipt_and_no_promise_credit():
    from aetherweave.simulation import annual_choices

    api.start_life(42)
    target = "mother_of_prot_42"
    source = api.relationship_interact(1, target, "make_promise")["relationship_receipt"]
    before = snapshot()
    assert api.year_plan() == api.year_plan() and snapshot() == before
    result = api.play_planned_year(2, "bond:" + target)
    row = result["year_summary"]["participation"]
    assert row["event_index"] == result["plan_receipt"]["path_evidence"]["event_index"]
    assert [(c["target_id"], c["status"]) for c in row["contacts"]] == [(target, "participates")]
    w = api.current.get().world
    assert any("annual_contact" in m.tags and f"event_index:{row['event_index']}" in m.tags
               for m in w.characters[target].memories)
    with pytest.raises(DecisionRefused):
        api.relationship_interact(3, target, "keep_promise", source["event_index"])
    assert not api.living_moment_status()["recent"]
    assert annual_choices.participation_receipt(Session.model_validate_json(json.loads(before)["active"]).world,
                                                w, "bond:" + target) == row


def test_explicit_willing_contact_beyond_group_cutoff_never_auto_substituted():
    from aetherweave.simulation.annual_choices import contact_candidates

    api.start_life(1)
    for rev in range(1, 14):
        api.play_one_year(rev, "drift")
    raw = snapshot()
    world = api.current.get().world
    ranked = contact_candidates(world, world.current_year, "social")
    target = ranked[3].to_id
    ids = [c["id"] for c in api.year_plan()["choices"]]
    assert "social_time" not in ids and "bond:" + target in ids
    assert all("bond:" + e.to_id not in ids for e in ranked[:3])
    assert snapshot() == raw
    with pytest.raises(DecisionRefused):
        api.play_planned_year(14, "social_time")
    assert snapshot() == raw
    fresh = api.play_planned_year(14, "bond:" + target)
    info = fresh["year_summary"]["participation"]
    assert [c["target_id"] for c in info["contacts"]] == [target]
    assert api.current.get().world.event_log[info["event_index"]].involved == [target]


def adult_study_catalog(seed):
    api.start_life(seed)
    assert "study_options_v1" not in api.life_action_catalog()
    for rev in range(1, 14):
        api.play_one_year(rev, "drift")
    saved = snapshot()
    routes = api.life_action_catalog()["study_options_v1"]
    assert snapshot() == saved and "offer_digest" not in json.dumps(routes)
    assert routes["actor_id"] == api.current.get().world.protagonist_id
    assert 0 < len(routes["contacts"]) <= 12
    return routes


@pytest.mark.parametrize("seed,expected", [(420001, "decline"), (420005, "accept")])
def test_study_choice_exact_response_and_recovery(seed, expected):
    routes = adult_study_catalog(seed)
    first, second = routes["contacts"][:2]
    params = dict(target_id=first["target_id"], **routes["social"])
    before = snapshot()
    forecast = api.preview_living_moment(**params)
    assert forecast["response"] == expected and forecast["solo_study_v1"] == routes["solo"]
    assert forecast["minutes"] == 60 and forecast["quoted_cents"] == 0
    token = forecast["offer_digest"]
    with pytest.raises(DecisionRefused):
        api.living_moment_decide(14, **dict(params, target_id=second["target_id"]), offer_digest=token)
    assert snapshot() == before
    result = api.living_moment_decide(14, **params, offer_digest=token)
    receipt = result["moment_receipt"]
    assert receipt["response"] == expected
    saved = snapshot()
    assert engine_case.validate_portable(saved, 15)["revision"] == 15
    api.current.set(Session.model_validate_json(json.loads(saved)["active"]))
    world = api.current.get().world
    end = receipt["event_index"]
    accepted = expected == "accept"
    reply = world.event_log[end - int(accepted)]
    assert reply.actor_id == first["target_id"] and reply.tags[1] == "response"
    assert reply.cause_id == end - int(accepted) - 1
    for actor in (world.protagonist_id, first["target_id"]):
        assert sum(m.tags == ["living_moment", "completed", f"event_index:{end}"]
                   for m in world.characters[actor].memories) == int(accepted)
    if not accepted:
        assert first not in api.life_action_catalog()["study_options_v1"]["contacts"]
    with pytest.raises(DecisionRefused):
        api.living_moment_decide(14, **params, offer_digest=token)
    assert snapshot() == saved


def test_study_solo_instead_of_sending_and_no_reused_digest():
    routes = adult_study_catalog(420001)
    target = routes["contacts"][0]["target_id"]
    before = snapshot()
    q = api.preview_living_moment(target, **routes["social"])
    assert q["response"] == "decline"
    solo = q["solo_study_v1"]
    assert snapshot() == before
    with pytest.raises(DecisionRefused):
        api.life_action_decide(14, **solo, offer_digest=q["offer_digest"])
    assert snapshot() == before
    world = api.current.get().world
    quote = confirm_once(solo["kind"], solo["parameters"], 0)
    assert quote["minutes"] == 60 and quote["activity_day"] == 1
    after = api.current.get().world
    assert after.graph == world.graph and after.characters[target] == world.characters[target]
    assert not api.living_moment_status()["recent"]
    assert routes["contacts"][0] in api.life_action_catalog()["study_options_v1"]["contacts"]
    assert engine_case.validate_portable(snapshot(), 15)["revision"] == 15


def test_study_separate_capacity_and_stage_guards():
    from aetherweave.simulation import everyday_agency, living_moments
    from unittest.mock import patch

    routes = adult_study_catalog(420001)
    before = snapshot()
    with patch.object(everyday_agency, "MAX_YEAR_MINUTES", 59):
        assert api.life_action_catalog()["study_options_v1"]["solo"] is None
        q = api.preview_living_moment(routes["contacts"][0]["target_id"], **routes["social"])
        assert "solo_study_v1" not in q
        with pytest.raises(DecisionRefused):
            api.preview_life_action(**routes["solo"])
    with patch.object(living_moments, "MAX_PER_YEAR", 0):
        alone = api.life_action_catalog()["study_options_v1"]
        assert not alone["contacts"] and alone["solo"] == routes["solo"]
    assert before == snapshot()
    api.current.get().revision = 1000
    assert "study_options_v1" not in api.life_action_catalog()


def test_study_last_day_and_actor_change():
    routes = adult_study_catalog(420001)
    solo = routes["solo"]
    activity = dict(solo["parameters"]["actions"][0], day=365)
    confirm_once("everyday", dict(actions=[activity], budget_cents=0), 0)
    current = api.life_action_catalog()["study_options_v1"]
    assert current["solo"] is None and current["contacts"]
    with pytest.raises(DecisionRefused):
        api.preview_life_action(**solo)
    target = current["contacts"][0]["target_id"]
    forecast = api.preview_living_moment(target, **current["social"])
    assert "solo_study_v1" not in forecast
    api.new_life(15, 42)
    switched = snapshot()
    assert "study_options_v1" not in api.life_action_catalog()
    with pytest.raises(DecisionRefused):
        api.living_moment_decide(15, target, **current["social"], offer_digest=forecast["offer_digest"])
    assert snapshot() == switched
    api.resume_life(16, 15)
    assert api.life_action_catalog()["study_options_v1"] == current
    assert engine_case.validate_portable(snapshot(), 17)["revision"] == 17


def test_study_unavailable_in_legacy_or_ended_life():
    world, children = legacy_fixtures.LegacyTest().fixture()
    for person in world.characters.values():
        person.finances.canonicalize()
        person.career.canonicalize_wage()
    world.schema_version = 2
    api.current.set(Session(world=world, revision=1))
    assert "study_options_v1" not in api.life_action_catalog()
    api.continue_as_heir(1, children[0].id)
    assert "study_options_v1" not in api.life_action_catalog()
    api.choose_legacy(2, "keep")
    assert api.life_action_catalog()["study_options_v1"]["actor_id"] == children[0].id


def test_reading_hour_succession_does_not_transfer_attendance():
    from aetherweave.simulation import reading_hour as reading

    world, children = legacy_fixtures.LegacyTest().fixture()
    for person in world.characters.values():
        person.finances.canonicalize()
        person.career.canonicalize_wage()
    world.schema_version = 2
    world.protagonist().death_year = None
    api.current.set(Session(world=world, revision=1))
    plan = dict(actions=[reading.step()], budget_cents=0)
    confirm_once("everyday", plan, 0)
    current = api.current.get().world
    record, = current.reading_hours_v1
    current.protagonist().death_year = current.current_year
    assert reading.KIND not in api.life_action_catalog()
    api.continue_as_heir(2, children[0].id)
    assert reading.KIND not in api.life_action_catalog()
    api.choose_legacy(3, "keep")
    q = confirm_once("everyday", plan, 0)
    inherited, own = api.current.get().world.reading_hours_v1
    assert inherited == record and own.actor_id == children[0].id != inherited.actor_id
    assert own.day == q["activity_day"] == (2 if record.contact_id == own.actor_id and record.contact_minutes else 1)
    assert engine_case.validate_portable(snapshot(), 5) == api.show_life_card()


def pending_legacy(cash=10000.0):
    world, children = legacy_fixtures.LegacyTest().fixture(cash=cash)
    for person in world.characters.values():
        person.finances.canonicalize()
        person.career.canonicalize_wage()
    api.current.set(Session(world=world, revision=1))
    return api.continue_as_heir(1, children[0].id)["legacy"]


@pytest.mark.parametrize(("field", "value"), [
    ("parent_name", "Someone else"), ("sibling_name", "Someone else"),
    ("sibling_id", None), ("share_cents", 1), ("share_cents", 0),
    ("inherited_cents", 500001), ("inherited_cents", 499980), ("memory", None),
])
@pytest.mark.parametrize("paused", [False, True])
def test_bad_pending_inheritance_refused_at_admission_and_write(field, value, paused):
    pending_legacy()
    if paused:
        api.new_life(2, 7)
    original = snapshot()
    packet = json.loads(original)
    key = "paused" if paused else "active"
    stored = json.loads(packet[key])
    scene = (stored["lives"]["2"] if paused else stored)["legacy"]
    scene[field] = value
    packet[key] = json.dumps(stored)
    modified = json.dumps(packet)
    rev = 3 if paused else 2
    with pytest.raises(ValueError, match="legacy"):
        engine_case.validate_portable(modified, rev)
    args = {"revision": rev, **({"slot": 2} if paused else {"choice_id": "share"})}
    with pytest.raises(ValueError, match="legacy"):
        engine_case.apply(dict(job_id="fixture", checkpoint=modified, base_revision=rev,
                               checkpoint_sha256=hashlib.sha256(modified.encode()).hexdigest(),
                               action="resume_life" if paused else "choose_legacy", args=args))
    assert snapshot() == original


@pytest.mark.parametrize(("cash", "expected"), [(0, 0), (0.01, 0), (0.03, 2), (0.05, 2), (10000, 500000)])
def test_legacy_half_even_paused_roundtrip_and_once(cash, expected):
    scene = pending_legacy(float(cash))
    assert scene["inherited_cents"] == expected
    api.new_life(2, 7)
    checkpoint = snapshot()
    assert engine_case.validate_portable(checkpoint, 3)["revision"] == 3
    assert api.resume_life(3, 2)["legacy"] == scene
    api.choose_legacy(4, "keep")
    saved = snapshot()
    with pytest.raises(ValueError, match="current stage"):
        api.choose_legacy(5, "keep")
    assert snapshot() == saved


def test_lifetime_revision_archive_and_event_bounds():
    from aetherweave.simulation import everyday_agency as agency
    api.start_life(1)
    for revision in range(1, 9):
        api.new_life(revision, revision + 1)
    full = snapshot()
    assert len(api.current.get().paused) == 8
    with pytest.raises(DecisionRefused, match="occupied"):
        api.new_life(9, 10)
    assert snapshot() == full
    api.resume_life(9, 1)
    api.current.get().revision = 999
    api.play_one_year(999, "drift")
    final = snapshot()
    assert engine_case.validate_portable(final, 1000)["revision"] == 1000
    with pytest.raises(ValueError, match="limit"):
        api.play_one_year(1000, "drift")
    assert snapshot() == final
    with pytest.raises(ValueError, match="size"):
        engine_case.validate_portable(" " * 1_100_001, 1000)
    world = api.current.get().world
    event = world.event_log[0]
    world.event_log = [event] * agency.MAX_EVENTS
    step = dict(kind="rest", subject="", amount_cents=0, minutes=60)
    with pytest.raises(ValueError, match="evidence capacity"):
        agency.preview(world, [step], 0)
    assert len(world.event_log) == agency.MAX_EVENTS


def test_historical_non_debited_estate_validates_without_rewrite():
    # Pre-cent owner archive. The historical writer left the parent balance intact.
    scene = pending_legacy()
    envelope = json.loads(snapshot())
    active = json.loads(envelope["active"])
    people = active["world"]["characters"]
    parent = people[active["legacy"]["parent_id"]]["finances"]
    parent["liquid_savings"] = 10000.0
    for person in people.values():
        person["finances"].pop("money_cents", None)
        job = person["career"].get("current_occupation")
        if job:
            job.pop("income_cents", None)
    envelope["active"] = json.dumps(active)
    old = json.dumps(envelope)
    assert engine_case.validate_portable(old, 2)["legacy"] == scene
    assert json.loads(json.loads(old)["active"]) == active


def test_open_inheritance_rejects_wrong_recipient_at_display_and_settlement():
    from dataclasses import replace
    pending_legacy()
    state = api.current.get()
    state.legacy = replace(state.legacy, sibling_name="Wrong sibling")
    original = snapshot()
    for operation in (api.show_life_card, lambda: api.choose_legacy(2, "share")):
        with pytest.raises(ValueError, match="legacy recipient"):
            operation()
        assert snapshot() == original
