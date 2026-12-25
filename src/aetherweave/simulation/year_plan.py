"""Opt-in, deterministic context-specific choices for one fictional year.

Offers are derived from the current canonical world; they are not guesses
from a narrator. The player selects an offered ID on an explicitly revisioned
card. No state or random draws are changed by inspection.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from aetherweave.agents.education_agent import education_focus_allowed
from aetherweave.simulation.annual_choices import participation
from aetherweave.simulation import life_paths, life_guide
from aetherweave.agents.skill_ladder_agent import SkillLadderAgent, load_skills_catalog
from aetherweave.models import ActionIntent, SkillProgress, WorldState, YearResult
from aetherweave.simulation.engine import commit_staged_world, default_director
from aetherweave.simulation.life_context import derive_life_context

MAX_SKILLS = 8
MAX_ASPIRATIONS = 5
PRACTICE_BONUS = 0.75
PRACTICE_STRESS = 0.04
RECOVERY_RELIEF = 0.12
MAX_CHOICES = 32


@dataclass(frozen=True)
class Choice:
    id: str
    label: str
    kind: str
    reason: str
    tradeoff: str
    skill: str | None = None
    target_id: str | None = None

    def card(self) -> dict[str, Any]:
        return {"id": self.id, "label": self.label, "reason": self.reason,
                "tradeoff": self.tradeoff, "skill": self.skill, "target_id": self.target_id}


def _balance(cents: int) -> str:
    dollars, remainder = divmod(abs(cents), 100)
    return ("-" if cents < 0 else "") + f"${dollars:,}.{remainder:02d}"


def _choices(world: WorldState) -> list[Choice]:
    char = world.protagonist()
    age = world.current_year - char.birth_year
    context = derive_life_context(world)
    if context.status == "deceased":
        return []
    family = participation(world, "family", menu=True)
    family_count = sum(row["status"] == "participates" for row in family[:3])
    out = [
        Choice("restore_balance", "Make room for rest and recovery", "rest",
               f"Recorded stress is {char.health.stress_load:.0%}.",
               "Reduces current stress by up to 12 percentage points; "
               "no intensive work or focused skill bonus this year."),
        Choice("health_focus", "Build healthy routines", "health",
               f"Recorded vitality is {char.health.vitality:.0f}/100, mental stability {char.health.mental_stability:.0f}/100.",
               "Directly improves vitality by up to 1.8, mental stability by up to 1.5, and reduces stress by up to seven points before other annual outcomes."),
        Choice("family_time", "Make family a priority", "family",
               f"Recorded family priority is {char.values_alignment.get('family', .5):.0%}.",
               f"Strengthens family priority by up to 6 points. Expected participants besides you: {family_count}. "
               "The year advances even if nobody joins."),
    ]
    if age >= 16 and context.status in {"free", "unemployed"}:
        out.append(Choice(
            "career_push", "Make an intensive career push", "career",
            f"Recorded career capital is {char.career.human_capital:.1f} / 120.",
            "Adds up to 1.6 career capital and 3.2 stress points during the year; "
            "no promotion, new job, or pay rise is guaranteed.",
        ))
    if education_focus_allowed(world, world.current_year):
        out.extend([
            Choice("education_study", "Prioritize higher education", "education_study",
                   f"Recorded schooling: {char.education_record.years_attended} years; {char.education_record.highest_degree or 'no degree yet'}.",
                   "Choose attendance in the current eligible college/graduate window. Intensive study adds up to 3 stress points and reduces actual earned wages to 70% this year if attendance occurs. A degree requires the recorded attendance threshold."),
            Choice("education_work", "Choose a non-study year", "education_work",
                   "You can choose whether to attend higher education during this window.",
                   "Declines enrollment this year; no graduation, job, or income is guaranteed. Later study cannot invent the missing attendance."),
        ])
    if age >= 18 and context.status in {"free", "unemployed", "retired"}:
        out.append(Choice("financial_focus","Protect the household budget","financial_focus",
                          f"Recorded savings: {_balance(char.finances.cents('liquid_savings'))}. "
                          f"Outstanding debt: {_balance(char.finances.cents('debt_principal'))}.",
                          "Reduces the discretionary share of after-tax income above essentials from 70% to 30%; adds up to 1.5 stress points. No cash or income is created."))
    if context.status in {"free", "unemployed", "retired"}:
        groups = {"family": family, "social": participation(world, "social", menu=True)}
        if any(row["status"] == "participates" for row in groups["social"][:3]):
            out.append(Choice("social_time","Make time for friends","social",
                              "You have existing living non-family contacts.",
                              "Only willing friends join. A declined outing is respected for the rest of the year."))
        # Stable bounded selection across both categories, never create a
        # person or relationship from a text request.
        for category in ("family","social"):
            # These are named choices only. Group turns retain their original roster.
            willing = [r for r in groups[category] if r["status"] == "participates" and len(r["target_id"]) <= 75]
            for row in willing[:2]:
                target = row["target_id"]
                rel = world.graph.get(char.id, target)
                person = world.characters[target]
                out.append(Choice(f"bond:{target}",f"Spend the year making time for {person.name}",category,
                                  f"Recorded outgoing trust: {rel.trust:.0f}/100.",
                                  "Spend time with this existing contact instead of the other plans. Their response depends on their existing attitude and conflict; their actual reaction becomes a recorded memory.",
                                  target_id=target))
    # A restricted life cannot bypass LifeContext through a conversational choice.
    if age >= 8 and context.status in {"free", "unemployed", "retired"}:
        catalog = load_skills_catalog()
        entries = {entry.id: entry for entry in catalog}
        for skill, progress in sorted(char.skills_ladder.items()):
            if skill not in entries or progress.level >= progress.ceiling:
                continue
            out.append(Choice(
                f"practice:{skill}", f"Focus practice on {entries[skill].name}", "practice",
                f"Recorded {entries[skill].name} skill is {progress.level:.2f} / {progress.ceiling:.2f}.",
                "+0.75 to the normal practice intensity for this skill; "
                "adds up to four current stress points. Ordinary events can intervene.",
                skill,
            ))
            if len(out) >= MAX_CHOICES - 2:
                break
        if age > 8 and len(char.skills_ladder) < MAX_SKILLS:
            candidates = sorted(
                (entry for entry in catalog if entry.id not in char.skills_ladder
                 and math.isfinite(char.skills.get(entry.id, 0.0))
                 and 0.0 <= char.skills.get(entry.id, 0.0) < entry.ceiling),
                key=lambda entry: (-getattr(char.traits, entry.trait_affinity), entry.id),
            )
            for entry in candidates:
                prior = char.skills.get(entry.id, 0.0)
                out.append(Choice(
                    f"learn:{entry.id}",
                    f"{'Continue' if prior else 'Begin'} learning {entry.name}", "learn",
                    f"{entry.name} has no ladder entry; its recorded skill is {prior:.2f} / {entry.ceiling:.2f}.",
                    "Starts tracking this skill at its recorded level, then trains it in the normal yearly tick "
                    "with focused practice; adds up to four current stress points.",
                    entry.id,
                ))
    return out[:MAX_CHOICES]


def describe(world: WorldState) -> dict[str, Any]:
    """Return the available year plans and grounded current-life context."""
    char = world.protagonist()
    occupation = char.career.current_occupation
    future = world.model_copy(deep=True) if world.schema_version == 1 else world
    if future is not world:
        future.schema_version = 2
    choices = [choice.card() for choice in _choices(future)]
    due = life_guide.due_promises(world)
    for choice in choices:
        for row in due:
            if choice["target_id"] == row["target_id"]:
                choice["tradeoff"] = row["note"] + " " + choice["tradeoff"]
    path = life_paths.history(world)
    return {
        "year": world.current_year, "name": char.name, "character_id": char.id,
        "age": (char.death_year if char.death_year is not None else world.current_year) - char.birth_year,
        "ruleset_version": world.schema_version,
        "next_year_ruleset": 2,
        "ruleset_notice": ("The next explicitly committed year uses corrected rules v2; prior records stay unchanged."
                           if world.schema_version == 1 else "Corrected rules v2."),
        "status": derive_life_context(world).status,
        "occupation": occupation.title if occupation else None,
        "education": char.education_record.highest_degree or None,
        "career_capital": round(char.career.human_capital, 2),
        "stress": round(char.health.stress_load, 4),
        "aspirations": [{"id": a.id, "title": a.title, "progress": a.progress, "achieved": a.achieved,
                         "basis": "World tag count, not independent evidence of personal accomplishment."}
                        for a in char.aspirations[:MAX_ASPIRATIONS]],
        "choices": choices,
        **({"due_promises": due} if due else {}),
        "life_path": path,
        "guide": life_guide.guide(world, choices, path),
        "skill_limit": MAX_SKILLS,
        "warning": "One selected plan advances exactly one fictional year. "
                   "The rest of the simulation still runs; the quoted direct effects are not forecasts.",
    }


class UnavailablePlan(ValueError):
    """An earlier offer is no longer available. Release its queued reservation."""


def run(world: WorldState, plan_id: str) -> tuple[YearResult, dict[str, Any]]:
    """Apply an offered plan atomically, including its pre-turn setup."""
    staged = world.model_copy(deep=True)
    result, receipt = _run_staged(staged, plan_id)
    WorldState.model_validate_json(staged.model_dump_json())
    commit_staged_world(world, staged, action="play_planned_year")
    return result, receipt


def _run_staged(world: WorldState, plan_id: str) -> tuple[YearResult, dict[str, Any]]:
    if type(plan_id) is not str or len(plan_id) > 80:
        raise ValueError("Select a year-plan ID from the current card.")
    selected = next((c for c in _choices(world) if c.id == plan_id), None)
    if selected is None:
        raise UnavailablePlan("That plan is unavailable. Read the current year plan and choose again.")
    char = world.protagonist()
    before_path = life_paths.snapshot(world)
    prior_count = len(world.event_log)
    director = default_director(world)
    before_stress = char.health.stress_load
    before_capital = char.career.human_capital
    before_family = char.values_alignment.get("family", .5)
    skill = selected.skill
    before_level = char.skills_ladder[skill].level if skill in char.skills_ladder else char.skills.get(skill, 0.0)
    if selected.kind in {"practice", "learn"}:
        trainer = next((agent for agent in director.agents if isinstance(agent, SkillLadderAgent)), None)
        if trainer is None or skill is None:
            raise RuntimeError("Selected skill-training capability is unavailable.")
        if selected.kind == "learn":
            entry = next(e for e in load_skills_catalog() if e.id == skill)
            char.skills_ladder[skill] = SkillProgress(skill=skill, level=before_level,
                                                     ceiling=entry.ceiling, learning_rate=entry.learning_rate)
            char.skills.setdefault(skill, 0.0)
        trainer.practice_focus = (skill, PRACTICE_BONUS)
        char.health.stress_load = min(1.0, before_stress + PRACTICE_STRESS)
        category, intensity = "focused_practice", 1.0
    elif selected.kind == "rest":
        char.health.stress_load = max(0.0, before_stress - RECOVERY_RELIEF)
        category, intensity = "recovery", 1.0
    elif selected.kind == "career":
        category, intensity = "career", 1.6
    elif selected.kind in {"education_study","education_work","financial_focus","social","family","health"}:
        category, intensity = selected.kind, 1.0
    else:
        raise ValueError("Unsupported offered plan.")
    direct_stress_delta = char.health.stress_load - before_stress
    description = selected.label
    if selected.kind in {"practice", "learn", "rest"}:
        description += f". Initial stress change: {direct_stress_delta * 100:+.1f} points."
    result = director.run_year(ActionIntent(
        category=category, description=description, intensity=intensity,
        targets=[selected.target_id] if selected.target_id else [],
    ))
    # Report observed annual changes separately from the direct intervention.
    # Existing agents can add or remove stress and advance skills during a tick.
    after = world.characters[char.id]
    receipt = {
        "plan_id": selected.id, "year": result.year, "character_id": char.id,
        "initial_stress_change": round(direct_stress_delta, 6),
        "observed_stress_change": round(after.health.stress_load - before_stress, 6),
        "observed_career_capital_change": round(after.career.human_capital - before_capital, 6),
        "observed_family_priority_change": round(after.values_alignment.get("family", .5) - before_family, 6),
    }
    recorded = life_paths.record(world, result.year, prior_count, before_path, plan_id=selected.id)
    if recorded is None:
        raise ValueError("Missing recorded plan evidence")
    receipt["path_evidence"] = recorded
    # Result events are independent copies; the live event in the staged
    # world is authoritative and its receipt must be presented consistently.
    for i, event in enumerate(result.events):
        if event.year == result.year and event.origin == "rule:engine" and event.category == "decision" and event.actor_id == char.id:
            result.events[i] = world.event_log[recorded["event_index"]].model_copy(deep=True)
    if skill is not None:
        receipt["skill"] = skill
        progress = after.skills_ladder.get(skill)
        receipt["observed_skill_change"] = round(progress.level - before_level, 6) if progress is not None else None
    return result, receipt
