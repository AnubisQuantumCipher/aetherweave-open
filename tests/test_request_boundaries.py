"""Disposable ordered plans and journey decisions at the public action boundary."""
import pytest

from aetherweave.models.state import WorldState
from aetherweave.simulation import life_actions as actions, personal_contracts, shared_journeys
from test_everyday_agency_v024 import step
from test_shared_journeys_v024 import fixture


def trip(mode="social", days=1, scope="local", cap=1000000, target="n"):
    return dict(target_id=target, mode=mode, days=days, scope=scope, budget_cents=cap)


def care(target="n", minutes=60):
    return step("care_visit", target, minutes)


def settle(w, kind, params):
    before = w.model_copy(deep=True)
    offer = actions.preview(w, kind, params)
    assert w.model_dump_json() == before.model_dump_json()
    token = offer["offer_digest"]
    actions.decide(w, kind, params, token)
    args = dict(kind=kind, parameters=params, offer_digest=token)
    actions.verify_transition(before, w, actions.ACTION, args)
    links = actions.response_links(w, len(before.event_log), kind, params)
    after = w.model_dump_json()
    with pytest.raises(ValueError):
        actions.decide(w, kind, params, token)
    assert w.model_dump_json() == after
    return offer, links


@pytest.mark.parametrize("kind", ["everyday", "journey"])
def test_exact_parent_pending_after_restart(kind):
    w = fixture()
    w.graph.get("n", "p").trust = 23.
    if kind == "everyday":
        params = dict(actions=[care()], budget_cents=0)
        retry = dict(actions=[care(minutes=90)], budget_cents=500)
        old = "2feae5cf5f620938a171bfd0f8f5ab3ad099eda5c8d5dc645d69c2f1022b9f37"
    else:
        params = trip()
        retry = trip("date", 3, "domestic", 1200000)
        old = "dde0939047d171a9305f0e940c5eef1bc81176d43c41fe9b54a757f0040ddd73"
    preview = actions.preview(w, kind, params)
    assert "this year" in preview["note"]
    raw = w.model_dump_json()
    with pytest.raises(ValueError):
        actions.decide(w, kind, params, "0" * 64)
    assert raw == w.model_dump_json()
    _, (link,) = settle(w, kind, params)
    assert link["response"] == "decline" and link["response_index"] == 4
    saved = w.model_dump_json()
    w = WorldState.model_validate_json(saved)
    assert personal_contracts.calendar(w, "p") == (1 if kind == "everyday" else 0)
    assert w.protagonist().finances.cents("liquid_savings") == 2000000
    with pytest.raises(ValueError, match="declined at event #4"):
        actions.decide(w, kind, retry, old)
    with pytest.raises(ValueError, match="declined"):
        actions.preview(w, kind, params)
    assert saved == w.model_dump_json()
    w.graph.get("n", "p").trust = 80.  # independent synthetic state, same recorded refusal
    with pytest.raises(ValueError, match="declined"):
        actions.preview(w, kind, retry)
    w.current_year += 1
    assert actions.preview(w, kind, retry)["year"] == w.current_year


def test_batched_care_does_not_turn_a_prediction_into_history():
    w = fixture(False)
    w.graph.get("n", "p").trust = 23.
    raw = w.model_dump_json()
    params = dict(actions=[care(), step("rest"), care(minutes=30)], budget_cents=0)
    with pytest.raises(ValueError, match="in this preview"):
        actions.preview(w, "everyday", params)
    assert w.model_dump_json() == raw
    assert not personal_contracts.Ledger(w, "p").declined_care


def test_distinct_participants_and_unrelated_activities():
    w = fixture(False)
    w.characters["other"] = w.characters["n"].model_copy(deep=True, update={"id": "other"})
    for a, b in (("n", "p"), ("p", "n")):
        w.graph.upsert(w.graph.get(a, b).model_copy(update={
            "from_id": "other" if a == "n" else a, "to_id": "other" if b == "n" else b}))
    w.graph.get("n", "p").trust = 23.
    _, (refusal,) = settle(w, "journey", trip())
    assert refusal["responder_id"] == "n" and refusal["completion_index"] is None
    assert "declined" in shared_journeys.eligibility(w, "n")["social_blocker"]
    _, links = settle(w, "everyday", dict(actions=[care(), step("rest"), care("other")], budget_cents=0))
    assert [(x["recipient_id"], x["response"]) for x in links] == [("n", "decline"), ("other", "accept")]
    assert [x["response_index"] for x in links] == [3, 5]
    ledger = personal_contracts.Ledger(w, "p")
    contacts = [dict(target_id=x, name=x) for x in ("n", "other")]
    assert ledger.catalog(w, contacts)["rules"]["care_visit"]["subjects"] == [{"id":"other","label":"other"}]
    _, (solo,) = settle(w, "journey", trip("solo", target="p"))
    assert solo["responder_id"] is None
    _, (other,) = settle(w, "journey", trip(target="other"))
    assert other["responder_id"] == "other" and other["response"] == "accept"
    assert shared_journeys.status(w)["days_used"] == 2


def test_budget_and_shorter_counteroffer_are_not_refusals():
    w = fixture()
    w.graph.get("n", "p").trust = 30.
    _, (constraint,) = settle(w, "journey", trip(cap=1))
    assert constraint["responder_id"] is None and constraint["reason"] == "budget_exceeded"
    quote, (alt,) = settle(w, "journey", trip("date", 14))
    assert alt["response"] == "alternative" and alt["responder_id"] == "n"
    assert alt["reason"] == "shorter_trip_preferred" and 7 in quote["alternative_days"]
    assert personal_contracts.calendar(w, "p") == 0
    q, (actual,) = settle(w, "journey", trip("date", 7))
    assert actual["response"] == "accept"
    assert actual["completion_index"] == len(w.event_log) - 1
    assert w.event_log[-1].cause_id == actual["response_index"]
    assert w.event_log[-2].cause_id == actual["request_index"]
    assert personal_contracts.calendar(w, "p") == 7
    assert w.protagonist().finances.cents("liquid_savings") == 2000000 - q["quoted_cents"]


def test_care_decline_does_not_prevent_travel_and_wrong_actor_fails_closed():
    w = fixture()
    w.graph.get("n", "p").trust = 28.
    _, (care_link,) = settle(w, "everyday", dict(actions=[care()], budget_cents=0))
    assert care_link["response"] == "decline"
    _, (link,) = settle(w, "journey", trip())
    assert link["response"] == "accept"
    w.event_log[link["response_index"]].actor_id = "p"
    with pytest.raises(ValueError, match="Missing travel response"):
        actions.response_links(w, link["request_index"], "journey", trip())
