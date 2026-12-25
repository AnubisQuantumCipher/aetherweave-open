"""Reading hour v1, in-memory fixtures only."""
import json
import pytest

from aetherweave.models.location import Location
from aetherweave.models.state import WorldState
from aetherweave.simulation import everyday_agency as agency, living_moments as moments
from aetherweave.simulation import personal_contracts as contracts, reading_hour as reading
from test_shared_journeys_v024 import fixture


def pair():
    w = fixture(False)
    w.locations["hometown"] = Location(id="hometown", name="Hometown")
    w.characters["n"].traits.openness = 1.
    w.characters["n"].traits.extraversion = .5
    w.protagonist().health.stress_load = .2
    return w


def commit(w):
    raw = w.model_dump_json()
    params = dict(actions=[reading.step()], budget_cents=0)
    q = agency.preview(w, **params)
    assert w.model_dump_json() == raw and q["activity_day"] == q[reading.KIND]["day"]
    before = w.model_copy(deep=True)
    args = dict(**params, offer_digest=q["offer_digest"])
    agency.decide(w, **args)
    agency.verify_transition(before, w, agency.ACTION, args)
    assert w.protagonist().finances == before.protagonist().finances
    assert w.graph == before.graph and w.characters["n"] == before.characters["n"]
    assert w.protagonist().health.stress_load == pytest.approx(.1975)
    restored = WorldState.model_validate_json(w.model_dump_json())
    assert restored.model_dump_json() == w.model_dump_json()
    with pytest.raises(ValueError, match="already"):
        agency.decide(w, **args)
    assert w.model_dump_json() == restored.model_dump_json()
    return q[reading.KIND]


@pytest.mark.parametrize("change,outcome,minutes,shared", [
    ("isolated", "solo", 0, 0), ("away", "solo", 0, 0), ("minor", "solo", 0, 0),
    ("interest", "declined", 0, 0), ("trust", "declined", 0, 0),
    ("quiet", "withdrew", 30, 0), ("tired", "withdrew", 30, 0), ("stress", "withdrew", 30, 0),
    ("ready", "discussed", 60, 30),
])
def test_outcomes(change, outcome, minutes, shared):
    w = pair()
    n = w.characters["n"]
    if change == "isolated":
        w.graph.edges.clear()
    if change == "away":
        n.location_id = "elsewhere"
    if change == "minor":
        n.birth_year = w.current_year - 17
    if change == "interest":
        n.traits.openness = 0.
    if change == "trust":
        w.graph.get("n", "p").trust = 24.
    if change == "quiet":
        n.traits.extraversion = -.1
    if change == "tired":
        n.health.vitality = 39.
    if change == "stress":
        n.health.stress_load = .65
    q = commit(w)
    assert (q["outcome"], q["contact_minutes"], q["discussion_minutes"]) == (outcome, minutes, shared)
    assert contracts.calendar(w, "n") == int(minutes > 0)
    assert contracts.calendar(w, "p") == 1 and agency.status(w)["remaining_activity_minutes"] == 9540
    assert w.event_log[1].involved == (["p", "n"] if shared else ["p"])
    assert moments.status(w)["remaining_proposals"] == 8 - int(bool(shared))
    assert not n.memories and len(w.protagonist().memories) == 1


@pytest.mark.parametrize("bad", ["day", "target", "minutes", "amount", "budget", "batch", "repeat", "digest"])
def test_no_custom_request(bad):
    w = pair()
    before = w.model_dump_json()
    row = reading.step()
    token = agency.preview(w, [row], 0)["offer_digest"]
    steps = [row]
    if bad == "day":
        row["day"] = 1
    if bad == "target":
        row["subject"] = "n"
    if bad == "minutes":
        row["minutes"] = 30
    if bad == "amount":
        row["amount_cents"] = 1
    if bad == "batch":
        steps.append(dict(kind="rest", subject="", minutes=60, amount_cents=0))
    if bad == "repeat":
        steps.append(reading.step())
    if bad == "digest":
        token = "0" * 64
    with pytest.raises(ValueError):
        agency.decide(w, steps, int(bad == "budget"), token)
    assert before == w.model_dump_json()


@pytest.mark.parametrize("bad", ["absent", "duplicate", "wrong_step", "profile", "outcome", "year", "day",
                                 "actor", "contact", "step_kind", "spent", "time", "description", "involved"])
def test_strict_history_binding(bad):
    w = pair()
    commit(w)
    doc = json.loads(w.model_dump_json())
    records = doc["reading_hours_v1"]
    step = doc["event_log"][1]
    if bad == "absent":
        del doc["reading_hours_v1"]
    elif bad == "duplicate":
        records.append(records[0])
    elif bad in {"wrong_step", "profile", "outcome", "year", "day", "actor", "contact"}:
        records[0].update({"wrong_step":{"step_index":2}, "profile":{"rule":2},
                           "outcome":{"outcome":"declined"}, "year":{"year":1999}, "day":{"day":2},
                           "actor":{"actor_id":"n"}, "contact":{"contact_id":"p"}}[bad])
    elif bad == "step_kind":
        step["tags"][2] = "v1"
    elif bad == "spent":
        step["impacts"]["spent_cents"] = 1
    elif bad == "time":
        step["impacts"]["minutes"] = 120
    elif bad == "description":
        step["description"] = "They promised to return."
    elif bad == "involved":
        step["involved"] = ["p"]
    with pytest.raises(ValueError):
        WorldState.model_validate_json(json.dumps(doc))


def walk(w):
    q = moments.preview(w, "n", ["walk"], "social", 0)
    return moments.decide(w, "n", ["walk"], "social", 0, q["offer_digest"])


def test_no_ordinary_bypass_or_credit():
    w = pair()
    w.graph.get("n", "p").trust = 20.
    assert walk(w).tags[5] == "decline"
    w.graph.get("n", "p").trust = 90.
    assert commit(w)["outcome"] == "solo"
    assert moments.status(w)["remaining_proposals"] == 7
    w = pair()
    assert commit(w)["discussion_minutes"] == 30
    assert walk(w).tags[1] == "completed"
    with pytest.raises(ValueError, match="limit"):
        walk(w)
    assert moments.status(w)["remaining_proposals"] == 6
    w = pair()
    walk(w)
    walk(w)
    q = agency.preview(w, [reading.step()], 0)
    assert q[reading.KIND]["outcome"] == "solo"


def test_replay_rejects_unearned_effect_and_blocked_capacity(monkeypatch):
    w = pair()
    before = w.model_copy(deep=True)
    q = agency.preview(w, [reading.step()], 0)
    commit(w)
    w.graph.get("n", "p").trust += 1.
    with pytest.raises(ValueError, match="replay"):
        agency.verify_transition(before, w, agency.ACTION,
                                 dict(actions=[reading.step()], budget_cents=0, offer_digest=q["offer_digest"]))
    monkeypatch.setattr(agency, "MAX_EVENTS", 2)
    with pytest.raises(ValueError, match="capacity"):
        agency.preview(before, [reading.step()], 0)


def test_paused_writer_retains_reader(monkeypatch):
    w = pair()
    pending = pair()
    q = agency.preview(pending, [reading.step()], 0)
    commit(w)
    saved = w.model_dump_json()
    monkeypatch.setattr(reading, "ALLOW_ENTRY", False)
    with pytest.raises(ValueError, match="paused"):
        agency.decide(pending, [reading.step()], 0, q["offer_digest"])
    assert not pending.event_log and not pending.reading_hours_v1
    restored = WorldState.model_validate_json(saved)
    assert restored.model_dump_json() == saved and moments.status(restored)["remaining_proposals"] == 7
    assert agency.status(restored)["kind_blockers"][reading.KIND]


def test_world_cap_and_unrelated_rest_still_work():
    w = pair()
    for sequence in range(64):
        w.current_year = 2000 + sequence
        offer = agency.preview(w, [reading.step()], 0)
        agency.decide(w, [reading.step()], 0, offer["offer_digest"])
    w.current_year = 2064
    saved = w.model_dump_json()
    assert len(w.reading_hours_v1) == 64
    with pytest.raises(ValueError, match="full"):
        agency.preview(w, [reading.step()], 0)
    assert w.model_dump_json() == saved
    rest = [dict(kind="rest", subject="", amount_cents=0, minutes=60)]
    q = agency.preview(w, rest, 0)
    agency.decide(w, rest, 0, q["offer_digest"])
    assert WorldState.model_validate_json(w.model_dump_json()).reading_hours_v1 == w.reading_hours_v1


def test_preference_change_stales_offer_and_wrong_transition_refused():
    w = pair()
    saved = w.model_copy(deep=True)
    token = agency.preview(w, [reading.step()], 0)["offer_digest"]
    w.characters["n"].traits.extraversion = -.2
    with pytest.raises(ValueError, match="altered"):
        agency.decide(w, [reading.step()], 0, token)
    assert not w.event_log
    commit(w)
    with pytest.raises(ValueError, match="attendance"):
        agency.verify_transition(saved, w, "play_one_year", {})
    assert contracts.calendar(w, "n") == 1 and moments.status(w)["remaining_proposals"] == 8


def test_legacy_omission_and_explicit_empty_record_rejected():
    w = pair()
    raw = w.model_dump_json()
    assert "reading_hours_v1" not in raw
    assert WorldState.model_validate_json(raw).model_dump_json() == raw
    with pytest.raises(ValueError, match="must be omitted"):
        WorldState.model_validate_json(json.dumps(dict(json.loads(raw), reading_hours_v1=[])))
