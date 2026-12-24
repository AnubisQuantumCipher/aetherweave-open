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
