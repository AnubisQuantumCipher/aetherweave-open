"""Read-only intent comparison over the existing authoritative annual offers.

The client maps a player's words to a closed objective and optional constraint.
An objective is a discussion, not a persisted instruction or consent to act.
No forecast, new plan, relationship, property purchase or world mutation.
"""
from __future__ import annotations

from typing import Any

from aetherweave.models import WorldState
from aetherweave.simulation import year_plan, relationship_journey, shared_ambitions
from aetherweave.simulation.annual_choices import family_ids

OBJECTIVES = ("", "home_savings", "career", "wellbeing", "education", "skills",
              "family", "relationship", "dating", "shared_home")
CONSTRAINTS = ("", "protect_stress", "protect_savings")
CONTACT_OBJECTIVES = {"family", "relationship", "dating", "shared_home"}
MAX_MATCHES = 8
MAX_OPTIONS = 3
MAX_EDGES = 100_000


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _contact(world: WorldState, target_id: str, name: str) -> tuple[list[dict], str | None]:
    """Never select a namesake by salience or silently substitute another person."""
    actor = world.protagonist_id
    if len(world.graph.edges) > MAX_EDGES:
        raise ValueError("Contact lookup capacity exceeded.")
    ids = {b if a == actor else a for a, b in world.graph.edges if actor in (a, b)}
    query = _normalize(name)
    matches = []
    for identifier in sorted(ids):
        if identifier == actor or identifier not in world.characters:
            continue
        person = world.characters[identifier]
        full = _normalize(person.name)
        if target_id and identifier != target_id:
            continue
        if query and query != full and query != full.split(" ", 1)[0]:
            continue
        if not target_id and not query:
            continue
        matches.append({"target_id": identifier, "name": person.name[:160],
                        "age": (person.death_year if person.death_year is not None else world.current_year) - person.birth_year,
                        "living": person.death_year is None and person.birth_year <= world.current_year})
        if len(matches) > MAX_MATCHES:
            return matches[:MAX_MATCHES], "Multiple contacts match; specify an exact recorded ID or full name."
    if len(matches) != 1:
        return matches, ("Multiple contacts match; choose the recorded contact explicitly."
                         if matches else "No existing contact matches this name or ID.")
    return matches, None


def _goal_ids(objective: str, target: str) -> tuple[str, ...]:
    return {
        "home_savings": ("financial_focus", "career_push", "education_work"),
        "career": ("career_push", "education_study", "practice:programming"),
        "wellbeing": ("restore_balance", "health_focus"),
        "education": ("education_study", "education_work", "learn:"),
        "skills": ("practice:", "learn:"),
        "family": ("bond:" + target,) if target else ("family_time", "bond:"),
        "relationship": ("bond:" + target,) if target else ("social_time", "family_time", "bond:"),
    }.get(objective, ())


def _matches(plan_id: str, prefixes: tuple[str, ...]) -> bool:
    return any(plan_id == p or (p.endswith(":") and plan_id.startswith(p)) for p in prefixes)


def compare(world: WorldState, revision: int, objective: str, constraint: str = "",
            target_id: str = "", contact_name: str = "", blocked: bool = False) -> dict[str, Any]:
    if (type(revision) is not int or not 1 <= revision <= 1000 or type(blocked) is not bool
            or type(objective) is not str or objective not in OBJECTIVES[1:]
            or type(constraint) is not str or constraint not in CONSTRAINTS
            or type(target_id) is not str or len(target_id) > 200
            or type(contact_name) is not str or len(contact_name) > 160):
        raise ValueError("Choose a supported objective and optional constraint.")
    if (target_id or contact_name) and objective not in CONTACT_OBJECTIVES:
        raise ValueError("A named contact requires a relationship or family objective.")
    p = year_plan.describe(world)
    current = p["life_path"]["current"]
    recent = p["life_path"]["recent"]
    last = recent[0] if recent else None
    if last:
        last = {k: last[k] for k in ("event_index", "year", "actor_id", "title", "plan_id", "before", "after", "observed")}
    all_choices = [] if blocked or revision >= 1000 else p["choices"]
    observed_constraint = None
    if last is not None and constraint:
        metric = "stress" if constraint == "protect_stress" else "cash"
        delta = last["observed"][metric]
        observed_constraint = {"event_index": last["event_index"], "metric": metric,
                               "observed_delta": delta,
                               "held_in_last_year": delta <= 0 if metric == "stress" else delta >= 0}
    goal = world.shared_ambition
    active_goal = ({"status": goal.status, "participant_id": goal.current_terms.participant_id,
                    "review_year": goal.current_terms.review_year, "deadline_year": goal.current_terms.deadline_year,
                    "status_tool": "shared_ambition_status"}
                   if goal is not None and goal.status == "active"
                   and goal.current_terms.protagonist_id == world.protagonist_id
                   and objective in {"home_savings", "shared_home"} else None)
    view = {"mode": "intent_comparison", "read_only": True, "revision": revision,
            "year": p["year"], "name": p["name"][:160], "character_id": p["character_id"],
            "objective": objective, "constraint": constraint or None,
            "ruleset_version": p["ruleset_version"], "ruleset_notice": p["ruleset_notice"],
            "current": current, "last_outcome": last, "last_constraint_observation": observed_constraint,
            "recorded_aspirations": p["aspirations"], "active_shared_home": active_goal, "suggested_discussion": None,
            "choices": [], "comparison": [], "total_choices": len(all_choices),
            "contact_matches": [], "contact": None, "blocker": None,
            "next_tool": None, "constraint_guaranteed": False,
            "commit_instruction": "Discussion is not consent. For an annual plan, the player must explicitly choose an exact offered ID and revision with play_planned_year. One fictional year advances.",
            "uncertainty": "Direct plan effects are not whole-year forecasts. A hard constraint cannot be guaranteed. Last outcome measures the entire recorded year, not causation. No new goal is saved by this read."}
    if all_choices and p.get("due_promises"):
        view["due_promises"] = p["due_promises"]
    from .life_extensions import intentions
    personal = intentions(world,world.protagonist_id)
    if personal:
        view["personal_life_threads"] = personal
    if objective in {"home_savings", "career", "wellbeing"} and goal is not None:
        thread = shared_ambitions.life_thread(world, revision, blocked=blocked)
        if thread is not None and thread["status"] in {"active", "countered"}:
            view["life_thread"] = thread
    if not all_choices:
        view["blocker"] = "No annual decision available at this committed revision."
    elif target_id or contact_name:
        matches, problem = _contact(world, target_id, contact_name)
        view["contact_matches"] = matches
        if problem:
            view["blocker"] = problem
        else:
            view["contact"] = matches[0]
            target_id = matches[0]["target_id"]
            if not matches[0]["living"]:
                view["blocker"] = "This recorded contact is not living; only historical memories are available."
            elif objective == "family" and target_id not in family_ids(world):
                view["blocker"] = "This contact is not recorded as family; use the relationship objective for an ordinary contact."
    elif objective in {"dating", "shared_home"}:
        view["blocker"] = "Choose a specific recorded contact; never infer the other person."
    if not view["blocker"] and objective in {"dating", "shared_home"}:
        # Preserve the established consent and proposal authority. Eligibility
        # is only a prerequisite; actual independent response needs a preview.
        if objective == "shared_home" and active_goal is not None:
            if active_goal["participant_id"] == target_id:
                view["next_tool"] = "shared_ambition_status"
                view["spoken_summary"] = "An active shared home-readiness agreement with this person is already recorded. Review its current measured progress and terms."
                return view
            view["blocker"] = "A shared home-readiness agreement with a different participant is already active."
            view["spoken_summary"] = view["blocker"]
            return view
        view["blocker"] = (relationship_journey.invitation_blocker(world, target_id) if objective == "dating"
                            else shared_ambitions.participant_blocker(world, target_id))
        if view["blocker"] is None:
            view["next_tool"] = "preview_relationship_journey" if objective == "dating" else "preview_shared_ambition"
            view["spoken_summary"] = "The recorded contact passes the prerequisite. Inspect the exact preview; their agreement is not guaranteed. No year advances."
            return view
    if not view["blocker"]:
        ids = _goal_ids(objective, target_id)
        family = family_ids(world) if objective == "family" else set()
        primary = [c for prefix in ids for c in all_choices if _matches(c["id"], (prefix,))
                   and (objective != "family" or c["target_id"] is None or c["target_id"] in family)]
        safeguard = ("restore_balance", "health_focus") if constraint == "protect_stress" else (
            ("financial_focus",) if constraint == "protect_savings" else ())
        alternatives = [c for prefix in safeguard for c in all_choices if c["id"] == prefix]
        # Preserve one primary choice and one genuine constraint-focused
        # alternative. Never imply the latter advances the primary objective.
        ordered = (primary[:1] + alternatives[:1] + primary[1:] + alternatives[1:]) if constraint else primary
        chosen = list({c["id"]: c for c in ordered}.values())[:MAX_OPTIONS]
        for c in chosen:
            k = c["id"]
            view["comparison"].append({"plan_id": k,
                "serves_objective": _matches(k, ids),
                "addresses_constraint": k in safeguard,
                "tradeoff": c["tradeoff"],
                "constraint_status": "not_guaranteed" if constraint else "not_requested"})
        view["choices"] = chosen
        # Current pressure and previously observed failure are discussion
        # signals, never predicted guarantees or authorization to advance.
        pressure = constraint == "protect_stress" and current["stress"] >= .6
        missed = observed_constraint is not None and not observed_constraint["held_in_last_year"]
        prefer = alternatives[0] if alternatives and (pressure or missed or not primary) else (primary[0] if primary else None)
        if prefer is not None and prefer in chosen:
            view["suggested_discussion"] = {"plan_id": prefer["id"], "reason":
                "Current stress is elevated." if pressure else
                "The previous measured year did not meet this constraint." if missed else
                "No primary plan is currently available." if not primary else
                "This is a currently offered plan addressing the primary objective."}
        if not primary:
            view["blocker"] = "No currently offered plan directly addresses this objective or exact contact."
            if objective == "relationship" and view["contact"]:
                view["next_tool"] = "relationship_scene"
                view["blocker"] = (f"Found {view['contact']['name']}. No annual plan targets this contact. "
                                   "Read their contact scene for current options. No action or agreement is implied.")
    if view["blocker"]:
        view["spoken_summary"] = view["blocker"]
        if view["choices"]:
            view["spoken_summary"] += " The listed alternatives address the constraint only."
    else:
        view["spoken_summary"] = "Compare the actual offered plans: " + "; ".join(c["label"] for c in view["choices"]) + "."
    if constraint:
        view["spoken_summary"] += " No offered plan guarantees the constraint over the whole year; ask which tradeoff the player accepts."
    if objective == "home_savings":
        view["spoken_summary"] += " Saving is preparation, not a recorded home purchase or a newly established joint goal."
    if view["suggested_discussion"]:
        view["spoken_summary"] += " " + view["suggested_discussion"]["reason"]
    if last is not None:
        view["spoken_summary"] += " The last recorded annual receipt gives measured consequences, not a forecast."
    if active_goal:
        view["spoken_summary"] += " Read the existing agreement for measured shared progress; it is not a property purchase."
    return view
