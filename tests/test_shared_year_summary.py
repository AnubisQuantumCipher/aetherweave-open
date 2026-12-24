"""In-memory Shared engine only. No player files, account or network."""

from pathlib import Path

import pytest

from aetherweave.simulation import create_initial_world, life_journal

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def game(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "integrations/chatgpt"))
    monkeypatch.syspath_prepend(str(ROOT / "integrations/sites/native/source"))
    import headless_api

    token = headless_api.current.set(headless_api.Session())
    try:
        yield headless_api
    finally:
        headless_api.current.reset(token)


def contracts(game):
    rows = game.life_action_catalog()["kinds"]
    return next(r for r in rows if r["kind"] == "everyday")["availability"]["contracts"]


def test_health_turn_includes_world_and_achievement_evidence(game):
    game.start_life(376)
    before = game.current.get().payloads()
    child = contracts(game)
    assert child["invoice_remaining_cents"] == {}
    assert child["invoice_actor_id"] is None
    assert child["rules"]["pay_bill"]["subjects"] == []
    with pytest.raises(ValueError, match="adult"):
        game.preview_life_action("everyday", {
            "actions": [{"kind": "pay_bill", "subject": "utilities",
                         "minutes": 15, "amount_cents": 12000}], "budget_cents": 12000,
        })
    assert before == game.current.get().payloads()
    card = game.play_planned_year(1, "health_focus")
    summary = card["year_summary"]
    assert summary["revision"] == card["revision"] == 2
    assert summary["finances"]["budget"] is None
    assert [e["title"] for e in summary["events"]] == [
        "Health decision", "Zara Rivera married", "Achievement: Peak Vigor",
    ]
    assert "plan causation" in summary["instruction"]
    saved = game.current.get().payloads()
    for e in summary["events"]:
        game.recorded_event_evidence(
            summary["revision"], summary["protagonist_id"], e["event_index"],
            e["event_year"], e["title"],
        )
    assert saved == game.current.get().payloads()
    next_turn = game.play_one_year(2, "drift")["year_summary"]
    assert all(e["event_index"] >= 3 for e in next_turn["events"])


def test_annual_budget_observed_not_predicted(game):
    game.start_life(42)
    for revision in range(1, 14):
        game.play_planned_year(revision, "health_focus")
    adult = contracts(game)
    assert adult["invoice_actor_id"] == game.current.get().world.protagonist_id
    assert adult["occupied_studio"] is None and adult["invoice_remaining_cents"]["utilities"] == 12000
    before = game.current.get().world.model_copy(deep=True)
    summary = game.play_planned_year(14, "education_study")["year_summary"]
    money = summary["finances"]
    budget = money["budget"]
    assert "tuition" in money["timing"]
    assert money["opening_annual_wage_cents"] == 0 < budget["gross_cents"]
    event = game.current.get().world.event_log[budget["event_index"]]
    assert event.title == "Household budget recorded"
    for key, value in event.impacts.items():
        assert type(budget[key]) is int and budget[key] == value
    assert money["debt_close_cents"] == (
        money["debt_open_cents"] + budget["borrowing_cents"]
        - budget["debt_service_cents"] + money["other_debt_change_cents"]
    )

    damaged = game.current.get().world.model_copy(deep=True)
    damaged.event_log[budget["event_index"]].impacts["gross_cents"] += 1
    with pytest.raises(ValueError, match="does not reconcile"):
        life_journal.year_summary(before, damaged, 15)


def test_overflow_has_revision_pinned_continuation():
    before = create_initial_world(42, canonical_money=True)
    after = before.model_copy(deep=True)
    from aetherweave.simulation.year_plan import run

    run(after, "health_focus")
    event = after.event_log[-1]
    after.event_log.extend(event.model_copy(deep=True) for _ in range(10))
    receipt = life_journal.year_summary(before, after, 2)
    assert len(receipt["events"]) == 12 < receipt["event_count"]
    cursor = receipt["next_cursor"]
    page = life_journal.life_journal(after, 2, cursor)
    assert [e["event_index"] for e in page["events"]] == list(range(12, receipt["event_count"]))
    with pytest.raises(ValueError, match="stale"):
        life_journal.life_journal(after, 3, cursor)


def test_wage_basis_is_ephemeral_and_bound_to_the_actual_budget(game):
    from aetherweave.models import WorldState
    from aetherweave.simulation.lifecycle_contract import verify_lifecycle_transition

    game.start_life(42)
    for revision in range(1, 14):
        game.play_planned_year(revision, "health_focus")
    before = game.current.get().world.model_copy(deep=True)
    result = game.play_planned_year(14, "education_study")
    finances = result["year_summary"]["finances"]
    budget = finances["budget"]
    pay = finances["payroll"]
    assert pay["budget_event_index"] == budget["event_index"]
    assert finances["opening_annual_wage_cents"] == 0
    assert pay["settlement_wage_cents"] == 2_714_000
    assert pay["intensive_study_attended"] and pay["study_pay_percent"] == 70
    assert pay["sick_pay_percent"] == 100 and pay["wage_reduction_cents"] == 814_200
    assert pay["after_tax_cents"] == 1_519_840
    assert pay["separate_tuition_debit_cents"] == 0
    after = game.current.get().world
    raw = after.model_dump_json()
    assert "_annual_wage_basis" not in raw
    restored = WorldState.model_validate_json(raw)
    assert "payroll" not in life_journal.year_summary(before, restored, 15)["finances"]
    assert restored.model_dump_json() == raw
    # A balanced counterfeit passes the cash-flow equation alone.
    for field in ("gross_cents", "tax_cents"):
        bad = after.model_copy(deep=True)
        impacts = bad.event_log[budget["event_index"]].impacts
        impacts[field] += 1 if field == "gross_cents" else -1
        impacts["discretionary_cents"] += 1
        with pytest.raises(ValueError, match="settlement wage"):
            verify_lifecycle_transition(before, bad, "play_planned_year")
    missing = after.model_copy(deep=True)
    missing._annual_wage_basis = None
    with pytest.raises(ValueError, match="lacks its wage basis"):
        verify_lifecycle_transition(before, missing, "play_planned_year")
    following = game.play_one_year(15, "drift")["year_summary"]["finances"]["payroll"]
    assert following["study_pay_percent"] == 100 and not following["intensive_study_attended"]


@pytest.mark.parametrize("wage,sick,study,gross", [
    (101, True, False, 50), (103, True, False, 52),
    (105, False, True, 74), (115, False, True, 80),
    (110, True, True, 38), (1, False, False, 1),
])
def test_payroll_single_rounding_and_rejection(wage, sick, study, gross):
    from aetherweave.models import money
    from aetherweave.simulation.budget_policy import WageBasis

    basis = WageBasis("p", 2014, wage, True, sick, study)
    tax = money.ratio(gross, 0.20)
    assert basis.reconcile(gross, tax)["after_tax_cents"] == gross - tax
    with pytest.raises(ValueError):
        basis.reconcile(gross + 1, tax)
    with pytest.raises(ValueError):
        basis.reconcile(gross, tax + 1)


def test_attended_without_employment_does_not_create_wages():
    from aetherweave.simulation.budget_policy import WageBasis

    basis = WageBasis("p", 2013, 0, False, False, True)
    pay = basis.reconcile(0, 0)
    assert pay["intensive_study_attended"] and not pay["employed"]
    assert pay["study_pay_percent"] == 100 and pay["wage_reduction_cents"] == 0
    with pytest.raises(ValueError, match="without an occupation"):
        WageBasis("p", 2013, 1, False, False, True).reconcile(1, 0)


def test_wrong_income_post_aborts_annual_turn(game, monkeypatch):
    from aetherweave import authority
    from aetherweave.simulation.engine import TurnAbortedError

    game.start_life(42)
    for revision in range(1, 14):
        game.play_planned_year(revision, "health_focus")
    previous = game.current.get().payloads()
    post = authority.money_post

    def faulty_post(old, credit, debit):
        value = post(old, credit, debit)
        return value + 1 if credit == 1_899_800 else value

    monkeypatch.setattr(authority, "money_post", faulty_post)
    with pytest.raises(TurnAbortedError) as rejected:
        game.play_planned_year(14, "education_study")
    assert "settlement wage" in str(rejected.value.__cause__)
    assert game.current.get().payloads() == previous
