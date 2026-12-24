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
    card = api.play_planned_year(plan["revision"], "education_study")
    assert (card["age"], card["year"], card["revision"]) == (19, 2014, 17)
    assert balances()["annual_income"] == salary * 7 // 10 == 3_038_000
    assert balances()["liquid_savings"] == 189_120 and balances()["debt_principal"] == 0
    finances = card["year_summary"]["finances"]
    budget = finances["budget"]
    assert finances["cash_close_cents"] == budget["savings_cents"] == 189_120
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
