"""Opt-in, deterministic context-specific choices for one fictional year.

Offers are derived from the current canonical world; they are not guesses
from a narrator. The player selects an offered ID on an explicitly revisioned
card. No state or random draws are changed by inspection.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from aetherweave.agents.skill_ladder_agent import SkillLadderAgent, load_skills_catalog
from aetherweave.models import ActionIntent, SkillProgress, WorldState, YearResult
from aetherweave.simulation.engine import commit_staged_world, default_director
from aetherweave.simulation.life_context import derive_life_context

MAX_SKILLS = 8
MAX_ASPIRATIONS = 5
PRACTICE_BONUS = 0.75
PRACTICE_STRESS = 0.04
RECOVERY_RELIEF = 0.12
MAX_CHOICES = 20


@dataclass(frozen=True)
class Choice:
    id: str
    label: str
    kind: str
    reason: str
    tradeoff: str
    skill: str | None = None

    def card(self) -> dict[str, Any]:
        return {"id": self.id, "label": self.label, "reason": self.reason,
                "tradeoff": self.tradeoff, "skill": self.skill}


def _choices(world: WorldState) -> list[Choice]:
    char = world.protagonist()
    age = world.current_year - char.birth_year
    context = derive_life_context(world)
    if context.status == "deceased":
        return []
    out = [
        Choice("restore_balance", "Make room for rest and recovery", "rest",
               f"Recorded stress is {char.health.stress_load:.0%}.",
               "Reduces current stress by up to 12 percentage points; "
               "no intensive work or focused skill bonus this year."),
        Choice("family_time", "Make family a priority", "family",
               f"Recorded family priority is {char.values_alignment.get('family', .5):.0%}.",
               "Strengthens family priority by up to 6 points; "
               "does not guarantee a relationship improvement."),
    ]
    if age >= 16 and context.status in {"free", "unemployed"}:
        out.append(Choice(
            "career_push", "Make an intensive career push", "career",
            f"Recorded career capital is {char.career.human_capital:.1f} / 120.",
            "Adds up to 1.6 career capital and 3.2 stress points during the year; "
            "no promotion, new job, or pay rise is guaranteed.",
        ))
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
    return {
        "year": world.current_year, "name": char.name, "character_id": char.id,
        "age": world.current_year - char.birth_year,
        "status": derive_life_context(world).status,
        "occupation": occupation.title if occupation else None,
        "education": char.education_record.highest_degree or None,
        "career_capital": round(char.career.human_capital, 2),
        "stress": round(char.health.stress_load, 4),
        "aspirations": [{"id": a.id, "title": a.title, "progress": a.progress, "achieved": a.achieved}
                        for a in char.aspirations[:MAX_ASPIRATIONS]],
        "choices": [choice.card() for choice in _choices(world)],
        "skill_limit": MAX_SKILLS,
        "warning": "One selected plan advances exactly one fictional year. "
                   "The rest of the simulation still runs; the quoted direct effects are not forecasts.",
    }


def run(world: WorldState, plan_id: str) -> tuple[YearResult, dict[str, Any]]:
    """Apply an offered plan atomically, including its pre-turn setup."""
    staged = world.model_copy(deep=True)
    result, receipt = _run_staged(staged, plan_id)
    commit_staged_world(world, staged)
    return result, receipt


def _run_staged(world: WorldState, plan_id: str) -> tuple[YearResult, dict[str, Any]]:
    if type(plan_id) is not str or len(plan_id) > 80:
        raise ValueError("Select a year-plan ID from the current card.")
    selected = next((c for c in _choices(world) if c.id == plan_id), None)
    if selected is None:
        raise ValueError("Select a year-plan ID from the current card.")
    char = world.protagonist()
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
    else:
        category, intensity = "family", 1.0
    direct_stress_delta = char.health.stress_load - before_stress
    description = selected.label
    if selected.kind in {"practice", "learn", "rest"}:
        description += f". Initial stress change: {direct_stress_delta * 100:+.1f} points."
    result = director.run_year(ActionIntent(
        category=category, description=description, intensity=intensity, targets=[char.id],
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
    if skill is not None:
        receipt["skill"] = skill
        progress = after.skills_ladder.get(skill)
        receipt["observed_skill_change"] = round(progress.level - before_level, 6) if progress is not None else None
    return result, receipt
