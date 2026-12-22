"""Identity and body domain patterns.

Tattoos, piercings, name/gender changes, surgical and aesthetic
modifications, weight shifts. Karma is mostly neutral here -- identity
and aesthetic choices read as personal autonomy, not moral valence.
Severity skews minor to moderate. Most builders mutate body_mods,
gender_identity, lifestyle_path, or coping_traits.
"""
from __future__ import annotations

import re
from typing import Callable

from aetherweave.models import WorldState
from aetherweave.simulation.action_classifier import (
    ClassifiedAction,
    Mutation,
    SEVERITY_MAJOR,
    SEVERITY_MINOR,
    SEVERITY_MODERATE,
    _add_coping_trait,
    _adjust_finances,
)


def _word_re(*phrases: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b", re.IGNORECASE)


# --------------------------------------------------------------------- #
# Domain-specific mutation helpers                                      #
# --------------------------------------------------------------------- #


def _add_body_mod(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.body_mods:
            prot.body_mods.append(name)
    return _fn


def _set_gender_identity(label: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().gender_identity = label
    return _fn


def _set_lifestyle(path: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().lifestyle_path = path
    return _fn


# --------------------------------------------------------------------- #
# Regex constants. More specific first; the main classifier walks       #
# first-match-wins.                                                     #
# --------------------------------------------------------------------- #

# Gender / identity (most consequential; check before tattoo/hair).
_RE_COME_OUT_TRANS = _word_re(
    "come out as trans", "come out as transgender", "transition", "begin transitioning",
)
_RE_COME_OUT_NONBINARY = _word_re(
    "come out as non-binary", "come out as nonbinary", "come out as enby",
    "identify as non-binary", "identify as nonbinary",
)
_RE_GENDER_SURGERY = _word_re(
    "gender confirmation surgery", "gender-affirming surgery", "gender reassignment surgery",
    "bottom surgery", "top surgery",
)
_RE_CHANGE_NAME = _word_re(
    "change my name legally", "legally change my name", "rename myself",
    "take a new name",
)

# Surgical / cosmetic.
_RE_RHINOPLASTY = _word_re("rhinoplasty", "nose job", "get a nose job")
_RE_BREAST_AUG = _word_re(
    "breast augmentation", "boob job", "get a boob job", "breast implants",
)
_RE_FACE_LIFT = _word_re("facelift", "face lift", "get a facelift")
_RE_LIPOSUCTION = _word_re("liposuction", "get lipo")
_RE_BOTOX = _word_re("get botox", "botox injection", "botox")

# Tattoos / piercings (placement-specific before generic).
_RE_FACE_TATTOO = _word_re(
    "get face tattoos", "face tattoo", "face tattoos", "tattoo my face",
)
_RE_FULL_SLEEVE = _word_re(
    "get a full sleeve tattoo", "full sleeve tattoo", "sleeve tattoo",
)
_RE_NECK_TATTOO = _word_re("neck tattoo", "tattoo my neck")
_RE_SEPTUM_PIERCE = _word_re("pierce my septum", "septum piercing", "get my septum pierced")
_RE_EAR_GAUGE = _word_re("stretch my ears", "gauge my ears", "ear gauges")

# Hair.
_RE_SHAVE_HEAD = _word_re("shave my head", "shave it all off", "buzz my head")
_RE_DYE_HAIR_BRIGHT = _word_re(
    "dye my hair pink", "dye my hair blue", "dye my hair green", "dye my hair purple",
    "dye my hair red", "dye my hair orange",
)
_RE_GROW_HAIR_LONG = _word_re("grow my hair out", "grow my hair long")

# Body composition.
_RE_GAIN_WEIGHT = re.compile(r"\bgain\s+\d{1,3}\s*(?:pounds|lbs|kilos|kg)\b", re.IGNORECASE)
_RE_LOSE_WEIGHT = re.compile(r"\blose\s+\d{1,3}\s*(?:pounds|lbs|kilos|kg)\b", re.IGNORECASE)
_RE_GET_RIPPED = _word_re(
    "get ripped", "build muscle", "bulk up", "get jacked",
)

# Lifestyle / aesthetic identity.
_RE_GO_GOTH = _word_re("go goth", "become a goth", "embrace goth")
_RE_GO_PUNK = _word_re("go punk", "become a punk")
_RE_GO_MINIMALIST = _word_re("go minimalist", "embrace minimalism")


# --------------------------------------------------------------------- #
# Builders. Each returns a ClassifiedAction.                            #
# --------------------------------------------------------------------- #


def _classify_come_out_trans(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Stepped into the truth",
        tags=["authored", "identity_body", "identity", "gender", "transition"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": +6.0, "stress_load": 0.15},
        mutations=[_set_gender_identity("trans"), _add_coping_trait("transitioning")],
        ripple_horizon=4,
    )


def _classify_come_out_nonbinary(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Outside the binary",
        tags=["authored", "identity_body", "identity", "gender", "nonbinary"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": +4.0, "stress_load": 0.08},
        mutations=[_set_gender_identity("nonbinary")],
        ripple_horizon=3,
    )


def _classify_gender_surgery(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Body matched the self",
        tags=["authored", "identity_body", "surgery", "gender"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -3.0, "mental_stability": +8.0, "stress_load": 0.1},
        mutations=[
            _add_body_mod("gender_affirming_surgery"),
            _adjust_finances(delta_savings=-30_000.0),
        ],
        ripple_horizon=4,
    )


def _classify_change_name(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="A new name on every paper",
        tags=["authored", "identity_body", "identity", "name_change"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": +2.0},
        mutations=[_add_coping_trait("self_renamed")],
        ripple_horizon=2,
    )


def _classify_rhinoplasty(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A different profile in the mirror",
        tags=["authored", "identity_body", "surgery", "cosmetic"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"vitality": -2.0, "mental_stability": +1.0},
        mutations=[
            _add_body_mod("rhinoplasty"),
            _adjust_finances(delta_savings=-8_000.0),
        ],
        ripple_horizon=2,
    )


def _classify_breast_aug(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A shape they chose",
        tags=["authored", "identity_body", "surgery", "cosmetic"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"vitality": -2.0, "mental_stability": +1.0},
        mutations=[
            _add_body_mod("breast_augmentation"),
            _adjust_finances(delta_savings=-12_000.0),
        ],
        ripple_horizon=2,
    )


def _classify_facelift(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Years lifted from the face",
        tags=["authored", "identity_body", "surgery", "cosmetic"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"vitality": -2.0, "mental_stability": +1.0},
        mutations=[
            _add_body_mod("facelift"),
            _adjust_finances(delta_savings=-15_000.0),
        ],
        ripple_horizon=2,
    )


def _classify_liposuction(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Sculpted on a table",
        tags=["authored", "identity_body", "surgery", "cosmetic"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"vitality": -2.0},
        mutations=[
            _add_body_mod("liposuction"),
            _adjust_finances(delta_savings=-9_000.0),
        ],
        ripple_horizon=2,
    )


def _classify_botox(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Smoothed the lines away",
        tags=["authored", "identity_body", "cosmetic"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={},
        mutations=[
            _add_body_mod("botox"),
            _adjust_finances(delta_savings=-600.0),
        ],
        ripple_horizon=0,
    )


def _classify_face_tattoo(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Ink across the face",
        tags=["authored", "identity_body", "tattoo", "face"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"stress_load": 0.05},
        mutations=[_add_body_mod("face_tattoo")],
        ripple_horizon=3,
    )


def _classify_full_sleeve(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="A sleeve of stories",
        tags=["authored", "identity_body", "tattoo", "sleeve"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={},
        mutations=[
            _add_body_mod("full_sleeve_tattoo"),
            _adjust_finances(delta_savings=-2_500.0),
        ],
        ripple_horizon=2,
    )


def _classify_neck_tattoo(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Ink above the collar",
        tags=["authored", "identity_body", "tattoo", "neck"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={},
        mutations=[_add_body_mod("neck_tattoo")],
        ripple_horizon=2,
    )


def _classify_septum(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="A new ring through the nose",
        tags=["authored", "identity_body", "piercing"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={},
        mutations=[_add_body_mod("septum_piercing")],
        ripple_horizon=0,
    )


def _classify_ear_gauge(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Ears stretched wider",
        tags=["authored", "identity_body", "piercing", "gauge"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={},
        mutations=[_add_body_mod("ear_gauges")],
        ripple_horizon=0,
    )


def _classify_shave_head(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Buzzed it all off",
        tags=["authored", "identity_body", "hair"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={},
        mutations=[_add_body_mod("shaved_head")],
        ripple_horizon=0,
    )


def _classify_dye_hair_bright(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="A color you can see across the street",
        tags=["authored", "identity_body", "hair", "dye"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={},
        mutations=[_add_body_mod("bright_dye")],
        ripple_horizon=0,
    )


def _classify_grow_hair(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Let it grow long",
        tags=["authored", "identity_body", "hair"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={},
        mutations=[_add_body_mod("long_hair")],
        ripple_horizon=0,
    )


def _classify_gain_weight(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The scale climbed",
        tags=["authored", "identity_body", "weight", "gain"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"vitality": -3.0, "stress_load": 0.05},
        mutations=[_add_body_mod("weight_gain"), _add_coping_trait("comfort_eater")],
        ripple_horizon=2,
    )


def _classify_lose_weight(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The scale fell",
        tags=["authored", "identity_body", "weight", "loss"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"vitality": +2.0, "mental_stability": +2.0},
        mutations=[_add_body_mod("weight_loss")],
        ripple_horizon=2,
    )


def _classify_get_ripped(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Built a body",
        tags=["authored", "identity_body", "fitness", "muscle"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"vitality": +4.0, "mental_stability": +2.0},
        mutations=[_add_body_mod("muscular"), _set_lifestyle("gym_rat")],
        ripple_horizon=2,
    )


def _classify_go_goth(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Dressed for the dark",
        tags=["authored", "identity_body", "aesthetic", "goth"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={},
        mutations=[_set_lifestyle("goth")],
        ripple_horizon=0,
    )


def _classify_go_punk(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Spikes and safety pins",
        tags=["authored", "identity_body", "aesthetic", "punk"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={},
        mutations=[_set_lifestyle("punk")],
        ripple_horizon=0,
    )


def _classify_go_minimalist(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Pared everything down",
        tags=["authored", "identity_body", "aesthetic", "minimalist"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={"stress_load": -0.03},
        mutations=[_set_lifestyle("minimalist")],
        ripple_horizon=0,
    )


# --------------------------------------------------------------------- #
# Pattern table. Order matters -- specific before generic.              #
# --------------------------------------------------------------------- #


PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    (_RE_GENDER_SURGERY, _classify_gender_surgery),
    (_RE_COME_OUT_TRANS, _classify_come_out_trans),
    (_RE_COME_OUT_NONBINARY, _classify_come_out_nonbinary),
    (_RE_CHANGE_NAME, _classify_change_name),
    (_RE_FACE_TATTOO, _classify_face_tattoo),
    (_RE_NECK_TATTOO, _classify_neck_tattoo),
    (_RE_FULL_SLEEVE, _classify_full_sleeve),
    (_RE_SEPTUM_PIERCE, _classify_septum),
    (_RE_EAR_GAUGE, _classify_ear_gauge),
    (_RE_RHINOPLASTY, _classify_rhinoplasty),
    (_RE_BREAST_AUG, _classify_breast_aug),
    (_RE_FACE_LIFT, _classify_facelift),
    (_RE_LIPOSUCTION, _classify_liposuction),
    (_RE_BOTOX, _classify_botox),
    (_RE_SHAVE_HEAD, _classify_shave_head),
    (_RE_DYE_HAIR_BRIGHT, _classify_dye_hair_bright),
    (_RE_GROW_HAIR_LONG, _classify_grow_hair),
    (_RE_GAIN_WEIGHT, _classify_gain_weight),
    (_RE_LOSE_WEIGHT, _classify_lose_weight),
    (_RE_GET_RIPPED, _classify_get_ripped),
    (_RE_GO_GOTH, _classify_go_goth),
    (_RE_GO_PUNK, _classify_go_punk),
    (_RE_GO_MINIMALIST, _classify_go_minimalist),
)


__all__ = ["PATTERNS"]
