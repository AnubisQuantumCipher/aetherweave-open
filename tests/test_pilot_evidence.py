from copy import deepcopy

import pytest

from scripts.pilot_evidence import GATES, InvalidEvidence, evaluate


def person(n, kind="observed_independent", through="2026-12-23"):
    return {
        "code": f"p-{n:012x}",
        "record_type": kind,
        "enrolled": "2026-11-23",
        "observed_through": through,
        "sessions": [{"day": 0, "voluntary": False}, {"day": 7, "voluntary": True}],
        "gates": dict.fromkeys(GATES, "pass"),
        "first_decision_seconds": 42,
        "would_return": True,
        "attached_to_character": True,
    }


def dataset(records):
    return {"schema": 1, "as_of": "2026-12-23", "records": records}


def test_empty_evidence_never_claims_success():
    report = evaluate(dataset([]))
    assert report["gates_without_success_or_with_failure"] == list(GATES)
    assert report["day_exact_voluntary_retention"]["30"]["fraction"] is None
    assert not report["target_cohort_observed"]
    assert not report["market_demand_proved"]


def test_excludes_synthetic_self_report_and_incomplete_follow_up():
    first = person(1)
    immature = person(2, through="2026-11-30")
    artificial = person(3, "synthetic")
    asserted = person(4, "self_reported_independent")
    report = evaluate(dataset([first, immature, artificial, asserted]))
    assert report["declared_independently_observed_records"] == 2
    assert report["synthetic_records_excluded"] == 1
    assert report["declared_self_reported_records_excluded"] == 1
    assert report["day_exact_voluntary_retention"]["7"]["fraction"] == 1.0
    assert report["day_exact_voluntary_retention"]["30"] == {
        "observed_denominator": 1, "voluntary_returns": 0,
        "unobserved_or_immature": 1, "fraction": 0.0,
    }


def test_prompted_returns_are_not_counted_and_failures_are_visible():
    p = person(1)
    p["sessions"][1]["voluntary"] = False
    p["gates"]["reload"] = "fail"
    report = evaluate(dataset([p]))
    assert report["day_exact_voluntary_retention"]["7"]["voluntary_returns"] == 0
    assert report["gates_without_success_or_with_failure"] == ["reload"]


def test_thirty_observations_is_not_commercial_proof():
    report = evaluate(dataset([person(x) for x in range(30)]))
    assert report["target_cohort_observed"] and report["target_day30_mature_observations"]
    assert not report["market_demand_proved"]


@pytest.mark.parametrize("mutation", [
    lambda p: p.update(code="alice@example.com"),
    lambda p: p.update(name="Alice"),
    lambda p: p.update(observed_through="2026-12-24"),
    lambda p: p.update(first_decision_seconds=True),
    lambda p: p["sessions"].append({"day": 7, "voluntary": True}),
    lambda p: p["sessions"][0].update(voluntary=True),
    lambda p: p["gates"].update(reload="yes"),
])
def test_rejects_invalid_or_identifying_records(mutation):
    p = person(1)
    mutation(p)
    with pytest.raises(InvalidEvidence):
        evaluate(dataset([p]))


def test_duplicate_participant_refused():
    p = person(1)
    with pytest.raises(InvalidEvidence):
        evaluate(dataset([p, deepcopy(p)]))
