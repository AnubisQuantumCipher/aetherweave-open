"""Run one disposable native job sequence. Seeds 1..30, one JSON row per commit."""

import argparse
import hashlib
import json
from time import perf_counter_ns

from engine_case import apply, inspect, validate_portable

POLICIES = ("drift", "family", "social")
MAX_COMMITS = 240


def decision(card, policy):
    stage = card["stage"]
    if stage == "playing":
        offered = {choice["id"] for choice in card["choices"]}
        return "play_one_year", {"choice_id": policy if policy in offered else "drift"}
    if stage == "legacy":
        choices = {row["id"] for row in card["legacy"]["choices"]}
        if "keep" not in choices:
            raise ValueError("Missing legacy fallback")
        return "choose_legacy", {"choice_id": "share" if "share" in choices else "keep"}
    if stage == "favor":
        return "answer_family_offer", {"choice_id": "accept"}
    if stage == "ended" and card["heirs"]:
        return "continue_as_heir", {"heir_id": card["heirs"][0]["id"]}
    raise ValueError("No supported transition")


def verify(card, checkpoint, rev, previous_year, action):
    restored = validate_portable(checkpoint, rev)
    expected = card.copy()
    receipt = expected.pop("year_summary", None)
    if expected != restored or card["revision"] != rev:
        raise ValueError("Checkpoint and decision disagree")
    if action == "play_one_year":
        if (
            card["year"] != previous_year + 1
            or receipt is None
            or receipt["revision"] != rev
            or receipt["from_year"] != previous_year
            or receipt["to_year"] != card["year"]
        ):
            raise ValueError("Annual receipt mismatch")
    elif receipt is not None or (previous_year is not None and card["year"] != previous_year):
        raise ValueError("Unexpected annual transition")


def check_memory(checkpoint, event, revision):
    if event is None:
        raise ValueError("No early record to verify")
    current = inspect(checkpoint, operation="life_journal", args={"limit": 1})
    args = {
        "revision": revision,
        "protagonist_id": current["protagonist_id"],
        "event_index": event["event_index"],
        "event_year": event["event_year"],
        "expected_title": event["title"],
    }
    evidence = inspect(checkpoint, operation="recorded_event_evidence", args=args)
    if (
        evidence["status"] != "recorded_fields_match"
        or evidence["read_only"] is not True
        or evidence["revision"] != revision
        or evidence["event"]["title"] != event["title"]
    ):
        raise ValueError("Original event unavailable")
    wrong = {**args, "expected_title": "Invented campaign event"}
    rejected = inspect(checkpoint, operation="recorded_event_evidence", args=wrong)
    if set(rejected) != {"error"} or not rejected["error"].startswith("Read refused."):
        raise ValueError(f"Unexpected mismatch response {rejected.get('status')}")


def run(seed):
    policy = POLICIES[(seed - 1) % len(POLICIES)]
    checkpoint = digest = previous_year = None
    first_event = None
    generation = 1
    action, args = "start_life", {"seed": seed}
    for rev in range(1, MAX_COMMITS + 1):
        job = {
            "job_id": f"campaign-{seed}-{rev}",
            "action": action,
            "args": args,
            "base_revision": rev - 1,
            "checkpoint": checkpoint,
            "checkpoint_sha256": digest,
        }
        start = perf_counter_ns()
        result = apply(job)
        elapsed = perf_counter_ns() - start
        card, checkpoint = result["card"], result["checkpoint"]
        verify(card, checkpoint, rev, previous_year, action)
        data = checkpoint.encode()
        digest = hashlib.sha256(data).hexdigest()
        previous_year = card["year"]
        if action == "continue_as_heir":
            generation += 1
        status = "running"
        if card["stage"] == "ended" and not card["heirs"]:
            status = "no_heir"
        elif generation == 3 and action == "play_one_year":
            status = "third_generation_year"
        if first_event is None and card.get("year_summary", {}).get("events"):
            first_event = card["year_summary"]["events"][0]
        if status != "running":
            check_memory(checkpoint, first_event, rev)
        print(
            json.dumps(
                {
                    "seed": seed,
                    "policy": policy,
                    "revision": rev,
                    "year": previous_year,
                    "generation": generation,
                    "action": action,
                    "args": args,
                    "stage": card["stage"],
                    "size": len(data),
                    "sha256": digest,
                    "engine_ns": elapsed,
                    "status": status,
                }
            ),
            flush=True,
        )
        if status != "running":
            return
        action, args = decision(card, policy)
        args["revision"] = rev
    raise RuntimeError("Censored at commit limit")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed", type=int, choices=range(1, 31))
    run(parser.parse_args().seed)
