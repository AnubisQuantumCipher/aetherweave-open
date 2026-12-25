"""Reproduce the independent AetherWeave behavioral audit on the current checkout.

From the repository root run python -B tests/behavior_audit.py
using the project's installed dependencies. Uses only synthetic in-memory
worlds. No MCP connection, save file, service, API key or network is needed.
Output reports observations. Exit 1 signals a violated behavioral expectation.
"""
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path.cwd()
NATIVE = ROOT / "integrations/sites/native"
REQUIRED = ("src/aetherweave/simulation/engine.py", "integrations/chatgpt/continuity.py",
            "integrations/sites/native/source/engine_case.py")
if not all((ROOT / f).is_file() for f in REQUIRED):
    raise SystemExit("Run from the root of the AetherWeave source checkout.")
for key in ("AETHERWEAVE_LLM", "AETHERWEAVE_EMBEDDING", "AETHERWEAVE_STORYTELLER",
            "AETHERWEAVE_ALPHA_DB"):
    os.environ.pop(key, None)
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "integrations/chatgpt"), str(NATIVE / "source")]

import engine_case  # noqa: E402
import headless_api  # noqa: E402
from aetherweave.models.family import FamilyTree  # noqa: E402
from aetherweave.simulation import living_relationships as social  # noqa: E402
from aetherweave.simulation.engine import create_initial_world, default_director  # noqa: E402

SEEDS = (100, 42, *range(30))
MAX_YEARS = 102


def reference_check():
    reference = json.loads((NATIVE / "tests/reference.json").read_text(encoding="utf-8"))
    actual = engine_case.cases()
    if len(actual) != 16 or len(reference) != 16:
        raise ValueError("Reference fixture length changed.")
    cards = hashes = 0
    for old, new in zip(reference, actual, strict=True):
        cards += old["card"] == new["card"]
        hashes += old["checkpoint_sha256"] == hashlib.sha256(new["checkpoint"].encode()).hexdigest()
    return {"matching_cards": cards, "matching_checkpoints": hashes}


def education(seed, rebuild):
    world = create_initial_world(seed)
    director = default_director(world)
    for _ in range(23):
        if rebuild:
            director = default_director(world)
        result = director.run_year(headless_api._actions(world)["family"])
        if result.death_occurred:
            break
    ed = world.protagonist().education_record
    return [ed.highest_degree, ed.years_attended]


def branch(world, choice):
    fork = world.model_copy(deep=True)
    action = headless_api._actions(fork)[choice]
    default_director(fork).run_year(action)
    return fork


def compare_turn(world, age, counts):
    if age == 5:
        counts["social_pairs"] += 1
        counts["same_social_graph"] += branch(world, "family").graph == branch(world, "social").graph
    if age >= 35 and age % 10 == 5:
        family = branch(world, "family").protagonist()
        counts["adult_pairs"] += 1
        counts["same_health"] += family.health == branch(world, "health").protagonist().health
        counts["different_career"] += family.career != branch(world, "career").protagonist().career


def inspect_life(world, counts):
    actor = world.protagonist_id
    log = world.event_log
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    parents = {"mother_of_" + actor, "father_of_" + actor}
    counts["lives"] += 1
    counts["empty_feeds"] += not social.world_updates(world)["events"]
    counts["dated_parent"] += any(
        "dating_start" in e.tags and parents.intersection(e.involved) for e in log)
    counts["birth_lives"] += any(e.origin == "agent:family" and "birth" in e.tags for e in log)
    counts["parent_child_cycles"] += bool(tree.parents.get(actor, set()) & tree.children.get(actor, set()))
    counts["marriage_lives"] += any(e.origin == "agent:family" and "marriage" in e.tags for e in log)


def lifetime(seed, policy, counts=None):
    w = create_initial_world(seed)
    arcs = []
    for age in range(5, 5 + MAX_YEARS):
        if counts is not None:
            counts["years"] += 1
            compare_turn(w, age, counts)
        choice = headless_api._actions(w).get(policy)
        result = default_director(w).run_year(choice)
        for event in result.events:
            if "storylet" in event.tags:
                arcs.append([event.year, event.title, dict(w.protagonist().qualities)])
        if result.death_occurred:
            break
    if w.protagonist().death_year is None:
        raise RuntimeError("End of life was not reached in the bounded run.")
    if counts is not None:
        inspect_life(w, counts)
    family = [(e.year, e.title, e.involved) for e in w.event_log
              if e.origin == "agent:family" and {"marriage", "birth"}.intersection(e.tags)]
    return {"death": w.protagonist().death_year, "family": family,
            "savings": w.protagonist().finances.liquid_savings, "arcs": arcs}


class InterruptedAgent:
    name = "review_fixture"

    def tick(self, world, year, rng_factory):
        world.protagonist().finances.liquid_savings = 98765.0
        raise ValueError("Synthetic interruption after a change")


def focused_checks():
    w = create_initial_world(42)
    target = next(c["id"] for c in social.contacts(w) if c["age"] >= 5)
    social.interact(w, target, "make_promise")
    default_director(w).run_year(None)
    result = default_director(w).run_year(None)
    missed = [e for e in result.events if e.origin == social.ORIGIN and "missed" in e.tags]
    if len(missed) != 1:
        raise RuntimeError("Expected one missed promise.")
    first = create_initial_world(42)
    default_director(first).run_year(headless_api._actions(first)["family"])
    test = create_initial_world(42)
    director = default_director(test)
    director.register(InterruptedAgent())
    try:
        director.run_year()
        outcome = "returned"
    except ValueError:
        outcome = "raised"
    return {"result_year": result.year, "missed_year": missed[0].year,
            "first_turn_income": first.protagonist().finances.annual_income,
            "first_turn_job": str(first.protagonist().career.current_occupation),
            "fault": outcome, "fault_year": test.current_year,
            "fault_savings": test.protagonist().finances.liquid_savings}


def main():
    reference = reference_check()
    checks = focused_checks()
    education_pairs = [[i, education(i, False), education(i, True)] for i in SEEDS[:20]]
    counts, matches = Counter(), Counter()
    arcs = {}
    for seed in SEEDS:
        baseline = lifetime(seed, "family", counts)
        if seed in SEEDS[:12]:
            if baseline["arcs"]:
                arcs[seed] = baseline["arcs"]
            for policy in ("health", "drift", "career"):
                alt = lifetime(seed, policy)
                for field in ("death", "family", "savings"):
                    matches[policy + "_" + field] += baseline[field] == alt[field]
    print(json.dumps(dict(reference=reference, checks=checks, education=education_pairs,
                          counts=counts, equal_to_family_out_of_12=matches, arcs=arcs), indent=2))
    failures = {
        "reference drift": min(reference.values()) != 16,
        "parent dating": counts["dated_parent"] > 0,
        "kinship cycle": counts["parent_child_cycles"] > 0,
        "incomplete death feed": counts["empty_feeds"] > 0,
        "education differs": any(row[1] != row[2] for row in education_pairs),
        "promise year differs": checks["result_year"] != checks["missed_year"],
        "fault changed state or returned": checks["fault"] != "raised" or checks["fault_year"] != 2000 or checks["fault_savings"] != 0.0,
        "unearned childhood income": checks["first_turn_job"] == "None" and checks["first_turn_income"] != 0.0,
        "social choices did not act on relationships": counts["same_social_graph"] == counts["social_pairs"],
        "health choices did not act on health": counts["same_health"] == counts["adult_pairs"],
        "missing story grant": any(title == "A first hustle" and not q.get("street_cred")
                                   for group in arcs.values() for _, title, q in group),
    }
    for reason, failed in failures.items():
        if failed:
            print("FAILED", reason, file=sys.stderr)
    return int(any(failures.values()))


if __name__ == "__main__":
    raise SystemExit(main())
