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
