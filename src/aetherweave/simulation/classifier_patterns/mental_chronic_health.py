"""Authored-action pattern catalog for the **mental_chronic_health** domain.

Covers psychiatric diagnoses (bipolar, schizophrenia, OCD, PTSD), chronic
disease milestones (cancer, dialysis, stroke), addiction crises and
recovery markers (overdose, rehab, sobriety chips), and disability /
institutionalization events. Karma drift is small here — most patterns
are morally neutral (illness happens to people, it is not a moral
failing); the few that involve deliberate self-harm carry mild negative
karma. Severity skews major because diagnoses reshape a life decade.

Each entry is ``(regex, builder)``; the main classifier walks first
match wins, so order matters — put specific phrases above broader ones.
"""
from __future__ import annotations

import re
from typing import Callable

from aetherweave.models import WorldState
from aetherweave.simulation.action_classifier import (
    ClassifiedAction,
    Mutation,
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
    SEVERITY_MINOR,
    _add_coping_trait,
    _adjust_finances,
)


# --------------------------------------------------------------------- #
# Local helpers — touch fields not exposed by action_classifier already.#
# --------------------------------------------------------------------- #


def _word_re(*phrases: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b", re.IGNORECASE)


def _add_mental_illness(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.mental_illnesses:
            prot.mental_illnesses.append(name)
    return _fn


def _add_body_mod(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.body_mods:
            prot.body_mods.append(name)
    return _fn


def _set_lifestyle(path: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().lifestyle_path = path
    return _fn


def _bump_karma_floor(amount: float) -> Mutation:
    """Tiny direct karma nudge for milestones (e.g. sobriety) that should
    persist even if the engine clamps the per-tick karma_delta. Capped at
    the Character.karma bounds (-100, 100)."""
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.karma = max(-100.0, min(100.0, prot.karma + amount))
    return _fn


# --------------------------------------------------------------------- #
# Regex catalog — specific first.                                       #
# --------------------------------------------------------------------- #

_RE_BIPOLAR = _word_re("diagnosed with bipolar", "bipolar disorder", "bipolar diagnosis")
_RE_MANIC_EPISODE = _word_re("manic episode", "full-blown mania", "manic break")
_RE_SCHIZOPHRENIA = _word_re("develop schizophrenia", "diagnosed with schizophrenia", "hear voices", "auditory hallucinations")
_RE_OCD = _word_re("get OCD therapy", "diagnosed with OCD", "obsessive compulsive disorder")
_RE_PTSD = _word_re("diagnosed with PTSD", "PTSD from the war", "ptsd diagnosis", "combat ptsd")
_RE_DEPRESSION = _word_re("clinical depression", "diagnosed with depression", "major depressive disorder")
_RE_ANXIETY = _word_re("diagnosed with anxiety", "generalized anxiety disorder", "panic disorder")
_RE_EATING_DISORDER = _word_re("diagnosed with anorexia", "diagnosed with bulimia", "eating disorder diagnosis")
_RE_BORDERLINE = _word_re("borderline personality", "diagnosed with bpd")

_RE_REHAB = _word_re("go into rehab", "check into rehab", "rehab for heroin", "rehab for cocaine", "enter rehab")
_RE_OVERDOSE = _word_re("overdose on fentanyl", "heroin overdose", "fentanyl overdose", "opioid overdose")
_RE_SOBER_CHIP = _word_re("AA chip", "one year sober", "five years sober", "ten years sober", "sobriety chip")

_RE_CANCER_LATE = _word_re("stage 4 cancer", "stage four cancer", "terminal cancer", "diagnosed with stage 4")
_RE_KIDNEY = _word_re("kidney failure", "start dialysis", "go on dialysis", "renal failure")
_RE_STROKE = _word_re("survive a stroke", "had a stroke", "suffer a stroke")
_RE_HEART_ATTACK = _word_re("survive a heart attack", "had a heart attack", "myocardial infarction")
_RE_WHEELCHAIR = _word_re("become wheelchair-bound", "paralyzed from the waist", "use a wheelchair permanently", "spinal cord injury")
_RE_DEAF = _word_re("lose my hearing", "go deaf", "lose all hearing")
_RE_BLIND = _word_re("go blind", "lose my sight", "lose my vision")
_RE_AMPUTATION = _word_re("amputation", "lose a leg", "lose an arm", "amputated")

_RE_COMMIT_HOSPITAL = _word_re("commit to a mental hospital", "committed to a mental hospital", "voluntary commitment", "psychiatric ward")
_RE_ECT = _word_re("electroconvulsive therapy", "try ECT", "shock therapy")
_RE_SUICIDE_ATTEMPT = _word_re("attempt suicide", "survive a suicide attempt", "suicide attempt")
_RE_THERAPY_START = _word_re("start therapy", "begin therapy", "see a therapist", "begin counseling")
_RE_CHRONIC_PAIN = _word_re("chronic pain", "fibromyalgia diagnosis", "diagnosed with fibromyalgia", "live with chronic pain")


# --------------------------------------------------------------------- #
# Builders                                                              #
# --------------------------------------------------------------------- #


def _classify_bipolar(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A name for the swings",
        tags=["authored", "mental_chronic_health", "diagnosis", "bipolar"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -10.0, "stress_load": 0.25},
        mutations=[_add_mental_illness("bipolar_disorder"), _add_coping_trait("mood_cycler")],
        ripple_horizon=8,
    )


def _classify_manic_episode(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Up too high, then the fall",
        tags=["authored", "mental_chronic_health", "crisis", "mania"],
        severity=SEVERITY_MAJOR,
        karma_delta=-1.0,
        impacts={"mental_stability": -15.0, "stress_load": 0.35},
        mutations=[
            _add_mental_illness("bipolar_disorder"),
            _adjust_finances(delta_savings=-15_000.0),  # manic spending
        ],
        ripple_horizon=5,
    )


def _classify_schizophrenia(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The walls began to speak",
        tags=["authored", "mental_chronic_health", "diagnosis", "schizophrenia"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=0.0,
        impacts={"mental_stability": -22.0, "stress_load": 0.4},
        mutations=[
            _add_mental_illness("schizophrenia"),
            _add_coping_trait("voices"),
            _set_lifestyle("medicated"),
        ],
        ripple_horizon=10,
    )


def _classify_ocd(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Counting things into order",
        tags=["authored", "mental_chronic_health", "diagnosis", "ocd"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,  # therapy is constructive
        impacts={"mental_stability": +4.0, "stress_load": -0.05},
        mutations=[_add_mental_illness("ocd"), _add_coping_trait("in_therapy")],
        ripple_horizon=3,
    )


def _classify_ptsd(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The war kept happening",
        tags=["authored", "mental_chronic_health", "diagnosis", "ptsd"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -12.0, "stress_load": 0.3},
        mutations=[_add_mental_illness("ptsd"), _add_coping_trait("hypervigilant")],
        ripple_horizon=8,
    )


def _classify_depression(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The light went out for a while",
        tags=["authored", "mental_chronic_health", "diagnosis", "depression"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -10.0, "stress_load": 0.2},
        mutations=[_add_mental_illness("major_depression"), _add_coping_trait("medicated")],
        ripple_horizon=6,
    )


def _classify_anxiety(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The body wouldn't stop alarming",
        tags=["authored", "mental_chronic_health", "diagnosis", "anxiety"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.25},
        mutations=[_add_mental_illness("anxiety_disorder"), _add_coping_trait("in_therapy")],
        ripple_horizon=4,
    )


def _classify_eating_disorder(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A war fought against the plate",
        tags=["authored", "mental_chronic_health", "diagnosis", "eating_disorder"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -10.0, "mental_stability": -10.0, "stress_load": 0.25},
        mutations=[_add_mental_illness("eating_disorder"), _add_coping_trait("body_image")],
        ripple_horizon=6,
    )


def _classify_borderline(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The intensity got a name",
        tags=["authored", "mental_chronic_health", "diagnosis", "bpd"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -8.0, "stress_load": 0.2},
        mutations=[_add_mental_illness("borderline_personality"), _add_coping_trait("dialectical_skills")],
        ripple_horizon=6,
    )


def _classify_rehab(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Checked in to come back",
        tags=["authored", "mental_chronic_health", "rehab", "recovery"],
        severity=SEVERITY_MAJOR,
        karma_delta=+4.0,  # choosing recovery
        impacts={"vitality": +5.0, "mental_stability": +6.0, "stress_load": -0.1},
        mutations=[
            _add_coping_trait("in_recovery"),
            _set_lifestyle("recovery"),
            _adjust_finances(delta_savings=-20_000.0),
        ],
        ripple_horizon=5,
    )


def _classify_overdose(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The needle nearly won",
        tags=["authored", "mental_chronic_health", "overdose", "crisis"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-2.0,
        impacts={"vitality": -25.0, "mental_stability": -10.0, "stress_load": 0.4},
        mutations=[
            _add_coping_trait("drug_use"),
            _add_coping_trait("near_death"),
        ],
        ripple_horizon=8,
    )


def _classify_sober_chip(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A coin in the pocket",
        tags=["authored", "mental_chronic_health", "sobriety", "milestone"],
        severity=SEVERITY_MAJOR,
        karma_delta=+5.0,
        impacts={"mental_stability": +10.0, "stress_load": -0.15},
        mutations=[
            _add_coping_trait("sober"),
            _set_lifestyle("recovery"),
            _bump_karma_floor(+2.0),
        ],
        ripple_horizon=4,
    )


def _classify_cancer_late(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The scan came back stage four",
        tags=["authored", "mental_chronic_health", "diagnosis", "cancer", "terminal"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=0.0,
        impacts={"vitality": -35.0, "mental_stability": -12.0, "stress_load": 0.4},
        mutations=[_add_coping_trait("terminal_diagnosis")],
        ripple_horizon=10,
    )


def _classify_kidney_failure(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Three days a week on the machine",
        tags=["authored", "mental_chronic_health", "chronic", "dialysis"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -20.0, "stress_load": 0.3},
        mutations=[
            _add_coping_trait("dialysis_patient"),
            _set_lifestyle("medical_dependent"),
        ],
        ripple_horizon=8,
    )


def _classify_stroke(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The brain went dark, then back",
        tags=["authored", "mental_chronic_health", "stroke", "survival"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -22.0, "mental_stability": -6.0, "stress_load": 0.3},
        mutations=[_add_coping_trait("stroke_survivor")],
        ripple_horizon=7,
    )


def _classify_heart_attack(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The chest seized at the table",
        tags=["authored", "mental_chronic_health", "heart_attack", "survival"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -20.0, "stress_load": 0.3},
        mutations=[_add_coping_trait("cardiac_survivor")],
        ripple_horizon=6,
    )


def _classify_wheelchair(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A new geometry of the world",
        tags=["authored", "mental_chronic_health", "disability", "wheelchair"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=0.0,
        impacts={"vitality": -15.0, "mental_stability": -10.0, "stress_load": 0.3},
        mutations=[
            _add_body_mod("wheelchair_user"),
            _add_coping_trait("disability"),
            _set_lifestyle("mobility_aided"),
        ],
        ripple_horizon=10,
    )


def _classify_deaf(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The world went quiet",
        tags=["authored", "mental_chronic_health", "disability", "deafness"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -8.0, "stress_load": 0.2},
        mutations=[
            _add_body_mod("deafness"),
            _add_coping_trait("disability"),
        ],
        ripple_horizon=8,
    )


def _classify_blind(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The light went out for good",
        tags=["authored", "mental_chronic_health", "disability", "blindness"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -10.0, "stress_load": 0.25},
        mutations=[
            _add_body_mod("blindness"),
            _add_coping_trait("disability"),
        ],
        ripple_horizon=8,
    )


def _classify_amputation(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A limb left on the table",
        tags=["authored", "mental_chronic_health", "disability", "amputation"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -12.0, "mental_stability": -8.0, "stress_load": 0.25},
        mutations=[
            _add_body_mod("amputation"),
            _add_coping_trait("phantom_limb"),
        ],
        ripple_horizon=7,
    )


def _classify_commit_hospital(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A locked door, a quiet room",
        tags=["authored", "mental_chronic_health", "institutionalization"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,  # asking for help counts as small +
        impacts={"mental_stability": +5.0, "stress_load": -0.05},
        mutations=[
            _add_coping_trait("hospitalized"),
            _set_lifestyle("institutional_care"),
        ],
        ripple_horizon=5,
    )


def _classify_ect(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A current through the dark",
        tags=["authored", "mental_chronic_health", "treatment", "ect"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": +4.0, "stress_load": 0.1},
        mutations=[
            _add_coping_trait("ect_patient"),
            _add_mental_illness("treatment_resistant_depression"),
        ],
        ripple_horizon=4,
    )


def _classify_suicide_attempt(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A door that did not close",
        tags=["authored", "mental_chronic_health", "crisis", "suicide_attempt"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-2.0,
        impacts={"vitality": -20.0, "mental_stability": -20.0, "stress_load": 0.4},
        mutations=[
            _add_coping_trait("attempt_survivor"),
            _add_mental_illness("major_depression"),
        ],
        ripple_horizon=10,
    )


def _classify_chronic_pain(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A body that never quite settles",
        tags=["authored", "mental_chronic_health", "chronic", "pain"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -8.0, "mental_stability": -6.0, "stress_load": 0.25},
        mutations=[
            _add_coping_trait("chronic_pain"),
            _add_mental_illness("chronic_pain_syndrome"),
        ],
        ripple_horizon=6,
    )


def _classify_therapy_start(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A weekly hour for the mind",
        tags=["authored", "mental_chronic_health", "therapy", "growth"],
        severity=SEVERITY_MINOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +3.0, "stress_load": -0.05},
        mutations=[_add_coping_trait("in_therapy")],
        ripple_horizon=2,
    )


# --------------------------------------------------------------------- #
# Pattern table — first match wins.                                     #
# --------------------------------------------------------------------- #

PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    # Specific psych diagnoses first.
    (_RE_BIPOLAR, _classify_bipolar),
    (_RE_MANIC_EPISODE, _classify_manic_episode),
    (_RE_SCHIZOPHRENIA, _classify_schizophrenia),
    (_RE_OCD, _classify_ocd),
    (_RE_PTSD, _classify_ptsd),
    (_RE_DEPRESSION, _classify_depression),
    (_RE_ANXIETY, _classify_anxiety),
    (_RE_EATING_DISORDER, _classify_eating_disorder),
    (_RE_BORDERLINE, _classify_borderline),
    # Substance crisis / recovery.
    (_RE_OVERDOSE, _classify_overdose),
    (_RE_REHAB, _classify_rehab),
    (_RE_SOBER_CHIP, _classify_sober_chip),
    # Severe / chronic disease.
    (_RE_CANCER_LATE, _classify_cancer_late),
    (_RE_KIDNEY, _classify_kidney_failure),
    (_RE_STROKE, _classify_stroke),
    (_RE_HEART_ATTACK, _classify_heart_attack),
    # Disability acquisition.
    (_RE_WHEELCHAIR, _classify_wheelchair),
    (_RE_DEAF, _classify_deaf),
    (_RE_BLIND, _classify_blind),
    (_RE_AMPUTATION, _classify_amputation),
    # Institutional / aggressive treatment.
    (_RE_COMMIT_HOSPITAL, _classify_commit_hospital),
    (_RE_ECT, _classify_ect),
    (_RE_SUICIDE_ATTEMPT, _classify_suicide_attempt),
    # Other chronic conditions.
    (_RE_CHRONIC_PAIN, _classify_chronic_pain),
    # Broader, cheaper match last so it doesn't swallow specifics.
    (_RE_THERAPY_START, _classify_therapy_start),
)


__all__ = ["PATTERNS"]
