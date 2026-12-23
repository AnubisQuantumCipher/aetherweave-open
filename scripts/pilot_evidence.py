"""Offline, opt-in playtest summary. No telemetry, identities, or save access.

Each participant receives an independently assigned opaque code. This evaluator
checks records, not whether a human actually supplied them. Organic return
means start of a session not prompted by the protocol or facilitator.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

MAX_PARTICIPANTS = 100
MAX_SESSIONS_PER_PARTICIPANT = 120
MAX_INPUT_BYTES = 256_000
GATES = (
    "first_visit", "new_account", "first_choice", "reload", "second_device",
    "cross_account_isolation", "interrupted_decision", "portable_recovery",
    "grounded_relationship", "no_unauthorized_advance",
)
RECORD_TYPES = {"observed_independent", "self_reported_independent", "synthetic"}
ANSWER = {"pass", "fail", "not_observed"}
CODE = re.compile(r"p-[a-f0-9]{12}\Z")


class InvalidEvidence(ValueError):
    """Input did not satisfy the bounded, anonymous observation schema."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise InvalidEvidence(message)


def exact(obj: Any, fields: set[str], label: str) -> dict:
    require(type(obj) is dict and set(obj) == fields, f"invalid {label} fields")
    return obj


def iso(value: Any) -> date:
    require(type(value) is str and len(value) == 10, "invalid date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise InvalidEvidence("invalid date") from exc
    require(parsed.isoformat() == value, "date must be YYYY-MM-DD")
    return parsed


def bounded_list(value: Any, limit: int, label: str) -> list:
    require(type(value) is list and len(value) <= limit, f"invalid {label}")
    return value


def evaluate(dataset: Any) -> dict:
    root = exact(dataset, {"schema", "as_of", "records"}, "dataset")
    require(type(root["schema"]) is int and root["schema"] == 1, "schema mismatch")
    as_of = iso(root["as_of"])
    records = bounded_list(root["records"], MAX_PARTICIPANTS, "participant list")
    seen: set[str] = set()
    observed = []
    synthetic = 0
    self_reported = 0
    gate_counts = {gate: {"pass": 0, "fail": 0, "not_observed": 0} for gate in GATES}

    for item in records:
        participant = exact(item, {
            "code", "record_type", "enrolled", "observed_through", "sessions",
            "gates", "first_decision_seconds", "would_return", "attached_to_character",
        }, "participant")
        code = participant["code"]
        require(type(code) is str and bool(CODE.fullmatch(code)), "invalid anonymous code")
        require(code not in seen, "duplicate anonymous code")
        seen.add(code)
        kind = participant["record_type"]
        require(type(kind) is str and kind in RECORD_TYPES, "invalid recording method")
        enrolled = iso(participant["enrolled"])
        through = iso(participant["observed_through"])
        require(enrolled <= through <= as_of, "observation chronology invalid")
        age = (through - enrolled).days
        sessions = bounded_list(participant["sessions"], MAX_SESSIONS_PER_PARTICIPANT, "sessions")
        previous = -1
        unprompted_days = set()
        for raw in sessions:
            session = exact(raw, {"day", "voluntary"}, "session")
            n = session["day"]
            require(type(n) is int and 0 <= n <= age and n > previous, "invalid or duplicate session day")
            require(type(session["voluntary"]) is bool, "voluntary flag must be boolean")
            require(n != 0 or not session["voluntary"], "enrollment session is not an organic return")
            previous = n
            if session["voluntary"]:
                unprompted_days.add(n)
        gates = exact(participant["gates"], set(GATES), "gates")
        require(all(type(result) is str and result in ANSWER for result in gates.values()), "invalid gate result")
        seconds = participant["first_decision_seconds"]
        require(seconds is None or type(seconds) is int and 0 <= seconds <= 3600, "invalid timing")
        for key in ("would_return", "attached_to_character"):
            require(participant[key] is None or type(participant[key]) is bool, f"invalid {key}")
        if gates["first_choice"] == "pass":
            require(bool(sessions) and sessions[0]["day"] == 0, "passed first choice requires enrollment session")
        if kind == "synthetic":
            synthetic += 1
        elif kind == "self_reported_independent":
            self_reported += 1
        else:
            observed.append((participant, age, unprompted_days))
            for gate, result in gates.items():
                gate_counts[gate][result] += 1

    # Mature denominators exclude participants whose follow-up window remains
    # unobserved. Explicitly disclose excluded counts; no imputation.
    retention = {}
    for n in (1, 7, 30):
        eligible = [days for _, age, days in observed if age >= n]
        returns = sum(n in days for days in eligible)
        retention[str(n)] = {
            "observed_denominator": len(eligible), "voluntary_returns": returns,
            "unobserved_or_immature": len(observed) - len(eligible),
            "fraction": None if not eligible else returns / len(eligible),
        }

    timings = sorted(p["first_decision_seconds"] for p, _, _ in observed
                     if p["first_decision_seconds"] is not None)
    def yes_no(key: str) -> dict:
        answered = [p[key] for p, _, _ in observed if p[key] is not None]
        return {"answered": len(answered), "yes": sum(answered)}

    pilot_gates = {k: v for k, v in gate_counts.items()}
    missing = [k for k, v in pilot_gates.items() if v["pass"] == 0 or v["fail"] > 0]
    # This means observations are present, not that provenance or success was
    # externally certified. A failed observation cannot be silently excluded.
    return {
        "as_of": as_of.isoformat(),
        "declared_independently_observed_records": len(observed),
        "declared_self_reported_records_excluded": self_reported,
        "synthetic_records_excluded": synthetic,
        "gates": pilot_gates,
        "gates_without_success_or_with_failure": missing,
        "day_exact_voluntary_retention": retention,
        "first_decision": {"measured": len(timings), "within_120_seconds": sum(t <= 120 for t in timings)},
        "would_return": yes_no("would_return"),
        "attached_to_character": yes_no("attached_to_character"),
        "target_cohort_observed": len(observed) >= 30,
        "target_day30_mature_observations": retention["30"]["observed_denominator"] >= 30,
        "market_demand_proved": False,
        "limitations": [
            "Manual record classification is asserted by the observer, not independently authenticated.",
            "Exact-day returns exclude prompted sessions and immature/unobserved follow-up.",
            "Volunteer sampling is not representative and no commercial success threshold is inferred.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path)
    args = parser.parse_args()
    with args.records.open("rb") as file:
        raw = file.read(MAX_INPUT_BYTES + 1)
    require(len(raw) <= MAX_INPUT_BYTES, "input too large")
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, "duplicate JSON field")
            obj[key] = value
        return obj
    result = evaluate(json.loads(raw, object_pairs_hook=unique))
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
