"""Dark-crime authored-action pattern catalog.

Covers the catastrophic / major end of the criminal spectrum: serial
murder, kidnap-ransom, organ trafficking, hijacking, mass bombings,
school shootings, arson-for-insurance, human trafficking, cannibalism,
torture, and war crimes. Karma deltas skew -50..-25 and severity skews
major to catastrophic. Each pattern records a CrimeRecord, pushes
notoriety, and frequently leaves coping-trait scars.

The catalog is exposed as a ``PATTERNS`` tuple of ``(regex, builder)``
pairs the main classifier walks first-match-wins. Order matters within
this module too: more-specific phrasings come before broader ones so
"mass shooting at a school" wins over a general "shooting" matcher.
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
    _add_coping_trait,
    _add_crime_record,
    _adjust_finances,
    _bump_fame,
    _karma_with_caught_penalty,
    _kill_protagonist,
    _parse_prose_overrides,
    _seize_assets_on_caught,
    _set_location,
)


# --------------------------------------------------------------------- #
# Regex helper — mirrors action_classifier._word_re so the two stay in  #
# lockstep without importing a private symbol across modules.           #
# --------------------------------------------------------------------- #


def _word_re(*phrases: str) -> re.Pattern[str]:
    return re.compile(
        r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b",
        re.IGNORECASE,
    )


# --------------------------------------------------------------------- #
# Domain-specific mutation helpers. Each returns a Mutation closure.    #
# --------------------------------------------------------------------- #


def _bump_notoriety(amount: float) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.notoriety = max(-1.0, min(1.0, prot.notoriety + amount))
    return _fn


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


def _add_paranormal_mark(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.paranormal_marks:
            prot.paranormal_marks.append(name)
    return _fn


# --------------------------------------------------------------------- #
# Regexes — specific phrasings first.                                   #
# --------------------------------------------------------------------- #


_RE_SERIAL_KILLER = _word_re(
    "serial killer", "become a serial killer", "hunt women", "hunt victims",
    "stalk and kill", "kill again and again",
)
_RE_KIDNAP_CHILD = _word_re(
    "kidnap a child", "kidnap a kid", "abduct a child", "snatch a kid",
    "take a child for ransom",
)
_RE_KIDNAP_RANSOM = _word_re(
    "hold for ransom", "ransom kidnapping", "kidnap for ransom",
    "demand a ransom",
)
_RE_KIDNAP_TORTURE = _word_re(
    "kidnap and torture", "abduct and torture", "torture a hostage",
)
_RE_ORGAN_HARVEST = _word_re(
    "sell organs on the black market", "harvest organs", "organ harvesting",
    "sell a kidney on the black market", "black market organ",
)
_RE_HUMAN_TRAFFIC = _word_re(
    "human trafficking", "traffic humans", "smuggle people",
    "sell people into slavery", "run a trafficking ring",
)
_RE_HIJACK_PLANE = _word_re(
    "hijack a plane", "hijack an airliner", "hijack a commercial flight",
    "hijack a jet", "skyjack",
)
_RE_HIJACK_OTHER = _word_re(
    "hijack a bus", "hijack a train", "hijack a ferry", "hijack a ship",
    "carjack",
)
_RE_BOMB_GOV = _word_re(
    "bomb a government building", "bomb the capitol", "bomb city hall",
    "bomb a federal building", "blow up a federal building",
)
_RE_BOMB_PUBLIC = _word_re(
    "plant a bomb", "set off a bomb", "detonate an ied", "ied attack",
    "car bomb", "truck bomb", "pipe bomb", "letter bomb",
)
_RE_SCHOOL_SHOOTING = _word_re(
    "school shooting", "mass shooting at a school", "shoot up a school",
    "shoot up the school",
)
_RE_MASS_SHOOTING = _word_re(
    "mass shooting", "go on a shooting spree", "spray a crowd",
    "open fire on a crowd",
)
_RE_DRIVE_BY = _word_re(
    "drive-by shooting", "drive by shooting", "do a drive-by",
    "drive past and shoot",
)
_RE_ARSON_INSURANCE = _word_re(
    "arson for insurance", "burn down my house for the insurance",
    "torch the shop for the insurance", "insurance fire",
)
_RE_CANNIBALISM = _word_re(
    "cannibalism", "eat human flesh", "eat a person", "cannibalize",
    "become a cannibal",
)
_RE_WAR_CRIMES = _word_re(
    "war crimes", "commit war crimes", "massacre a village",
    "execute prisoners of war", "ethnic cleansing",
)
_RE_TERROR_CELL = _word_re(
    "join a terror cell", "run a terror cell", "become a terrorist",
    "lead a terror cell",
)
_RE_HATE_CRIME = _word_re(
    "hate crime", "lynching", "burn a cross",
)
_RE_POISONER = _word_re(
    "poison the water supply", "poison a town", "spike the punch",
    "poison the wells",
)
_RE_HITMAN = _word_re(
    "become a hitman", "work as a hitman", "contract killing",
    "take a contract on someone",
    # Mob-membership phrases — compound with verb so bare "Russian mob"
    # noun mentions still fall through to the broader robbery/extortion path.
    "join the Russian mob", "join the bratva", "join the yakuza", "join the triad",
    "kill for the Russian mob", "kill for the bratva",
    "made man for the family",
)
_RE_EXTORTION = _word_re(
    "extortion racket", "shake down businesses", "protection racket",
    "extort the neighborhood",
)
_RE_BLACKMAIL = _word_re(
    "blackmail", "extort someone", "shake someone down",
)
_RE_DRUG_KINGPIN = _word_re(
    "run a drug cartel", "become a drug lord", "drug kingpin",
    "lead the cartel",
    # Top-of-the-organisation phrasings. "cartel boss" / "syndicate" /
    # "underworld" / "criminal empire" / "mob heist" / "gangster" are all
    # boss-level mentions that ladder up to kingpin status.
    "become a cartel boss",
    "lead the syndicate", "run the syndicate",
    "lead the Russian mob", "run the bratva", "run the yakuza", "run the triad",
    "rule the underworld",
    "build a criminal empire",
    "become a gangster", "becomes a gangster",
    "pull a mob heist", "pulls a mob heist",
)
_RE_GUN_RUNNING = _word_re(
    "smuggle guns", "gun running", "run guns across the border",
    "arms dealer",
)
_RE_TRAFFICKING_DRUGS = _word_re(
    "traffic cocaine", "smuggle heroin", "smuggle fentanyl",
    "move kilos across the border",
)
_RE_TORTURE_PRISONER = _word_re(
    "torture a prisoner", "waterboard a prisoner", "rip out fingernails",
)
_RE_SNUFF = _word_re(
    "snuff film", "record a murder for money",
)
_RE_HOSTAGE = _word_re(
    "take hostages", "siege at the bank", "barricade with hostages",
)
_RE_PIRACY = _word_re(
    "piracy on the high seas", "board a yacht and rob it", "modern-day pirate",
)
_RE_DESECRATE = _word_re(
    "desecrate a grave", "rob graves", "grave robbing",
)
_RE_GENOCIDE = _word_re(
    "genocide", "commit genocide", "exterminate a people",
)
_RE_NECROPHILIA = _word_re(
    "necrophilia",
)
_RE_RITUAL_MURDER = _word_re(
    "ritual murder", "ritual killing", "sacrifice a victim",
)
_RE_HUMAN_EXPERIMENT = _word_re(
    "human experimentation", "experiment on people", "experiment on prisoners",
)
_RE_BIOWEAPON = _word_re(
    "release a bioweapon", "weaponize a pathogen", "spread anthrax",
)
_RE_NUKE = _word_re(
    "set off a nuke", "detonate a dirty bomb", "nuclear terrorism",
)


# --------------------------------------------------------------------- #
# Builders.                                                             #
# --------------------------------------------------------------------- #


def _classify_serial_killer(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="A pattern of bodies",
        tags=["authored", "dark_crime", "serial", "murder", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -35.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "serial_murder", severity=1.0, caught_p=0.6,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_coping_trait("haunted"),
            _add_mental_illness("antisocial_personality"),
            _bump_notoriety(0.5),
        ],
        ripple_horizon=10,
    )


def _classify_kidnap_child(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Stole a child from the world",
        tags=["authored", "dark_crime", "kidnap", "child", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-45.0, ov["force_caught"]),
        impacts={"mental_stability": -20.0, "stress_load": 0.45},
        mutations=[
            _add_crime_record(
                "child_kidnapping", severity=0.95, caught_p=0.65,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.35),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=10,
    )


def _classify_kidnap_torture(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Kept them alive to hurt them",
        tags=["authored", "dark_crime", "kidnap", "torture", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-48.0, ov["force_caught"]),
        impacts={"mental_stability": -28.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "kidnap_torture", severity=0.98, caught_p=0.6,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_mental_illness("sadism"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.4),
        ],
        ripple_horizon=10,
    )


def _classify_kidnap_ransom(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 500_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Wired a price for a person",
        tags=["authored", "dark_crime", "kidnap", "ransom"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-35.0, ov["force_caught"]),
        impacts={"mental_stability": -14.0, "stress_load": 0.4},
        mutations=[
            _add_crime_record(
                "kidnap_ransom", severity=0.9, caught_p=0.55,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.3),
        ],
        ripple_horizon=9,
    )


def _classify_organ_harvest(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 1_200_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Sold pieces of the dead",
        tags=["authored", "dark_crime", "organ", "trafficking"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-45.0, ov["force_caught"]),
        impacts={"mental_stability": -20.0, "stress_load": 0.45},
        mutations=[
            _add_crime_record(
                "organ_trafficking", severity=0.95, caught_p=0.55,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.4),
        ],
        ripple_horizon=9,
    )


def _classify_human_trafficking(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 2_500_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Trafficked the desperate",
        tags=["authored", "dark_crime", "trafficking", "slavery"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -22.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "human_trafficking", severity=1.0, caught_p=0.5,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _seize_assets_on_caught("human_trafficking", ov["force_caught"]),
            _bump_notoriety(0.5),
        ],
        ripple_horizon=10,
    )


def _classify_hijack_plane(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Seized the cockpit",
        tags=["authored", "dark_crime", "hijack", "aviation", "terror"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-45.0, ov["force_caught"]),
        impacts={"mental_stability": -18.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "airline_hijack", severity=1.0, caught_p=0.85,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.6),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=10,
    )


def _classify_hijack_other(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Took the wheel at gunpoint",
        tags=["authored", "dark_crime", "hijack"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-25.0, ov["force_caught"]),
        impacts={"stress_load": 0.3, "mental_stability": -10.0},
        mutations=[
            _add_crime_record(
                "hijack", severity=0.75, caught_p=0.6,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.2),
        ],
        ripple_horizon=7,
    )


def _classify_bomb_government(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="The blast tore the marble",
        tags=["authored", "dark_crime", "bombing", "terror", "government"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -25.0, "stress_load": 0.55},
        mutations=[
            _add_crime_record(
                "government_bombing", severity=1.0, caught_p=0.7,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.7),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=12,
    )


def _classify_bomb_public(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Lit a fuse in a crowd",
        tags=["authored", "dark_crime", "bombing", "terror"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-45.0, ov["force_caught"]),
        impacts={"mental_stability": -22.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "bombing", severity=0.95, caught_p=0.65,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.55),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=10,
    )


def _classify_school_shooting(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Children did not come home",
        tags=["authored", "dark_crime", "school_shooting", "mass_violence", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -40.0, "stress_load": 0.6},
        mutations=[
            _add_crime_record(
                "school_shooting", severity=1.0, caught_p=0.95,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.8),
            _add_mental_illness("antisocial_personality"),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=12,
    )


def _classify_mass_shooting(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="A magazine emptied into strangers",
        tags=["authored", "dark_crime", "mass_shooting", "mass_violence", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-48.0, ov["force_caught"]),
        impacts={"mental_stability": -30.0, "stress_load": 0.55},
        mutations=[
            _add_crime_record(
                "mass_shooting", severity=1.0, caught_p=0.9,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.7),
            _add_mental_illness("antisocial_personality"),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=11,
    )


def _classify_drive_by(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="The car rolled, the gun spoke",
        tags=["authored", "dark_crime", "drive_by", "shooting"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-30.0, ov["force_caught"]),
        impacts={"mental_stability": -12.0, "stress_load": 0.3},
        mutations=[
            _add_crime_record(
                "drive_by", severity=0.8, caught_p=0.45,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.25),
        ],
        ripple_horizon=7,
    )


def _classify_arson_insurance(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 200_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Bought a fire with a match",
        tags=["authored", "dark_crime", "arson", "insurance_fraud"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-25.0, ov["force_caught"]),
        impacts={"stress_load": 0.25},
        mutations=[
            _add_crime_record(
                "arson_insurance", severity=0.75, caught_p=0.55,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.1),
        ],
        ripple_horizon=6,
    )


def _classify_cannibalism(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Crossed the oldest line",
        tags=["authored", "dark_crime", "cannibalism", "taboo", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-48.0, ov["force_caught"]),
        impacts={"mental_stability": -32.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "cannibalism", severity=1.0, caught_p=0.5,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_mental_illness("psychosis"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.45),
        ],
        ripple_horizon=11,
    )


def _classify_war_crimes(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Orders that became atrocities",
        tags=["authored", "dark_crime", "war_crime", "atrocity", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -28.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "war_crimes", severity=1.0, caught_p=0.3,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_coping_trait("haunted"),
            _add_mental_illness("ptsd"),
            _bump_notoriety(0.4),
        ],
        ripple_horizon=12,
    )


def _classify_terror_cell(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Swore an oath to fire",
        tags=["authored", "dark_crime", "terror", "extremism"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-40.0, ov["force_caught"]),
        impacts={"mental_stability": -15.0, "stress_load": 0.45},
        mutations=[
            _add_crime_record(
                "terrorism", severity=0.95, caught_p=0.7,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.5),
            _set_lifestyle("militant_underground"),
        ],
        ripple_horizon=10,
    )


def _classify_hate_crime(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Hate worn as a uniform",
        tags=["authored", "dark_crime", "hate_crime", "trauma"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-32.0, ov["force_caught"]),
        impacts={"mental_stability": -10.0, "stress_load": 0.25},
        mutations=[
            _add_crime_record(
                "hate_crime", severity=0.8, caught_p=0.55,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.2),
        ],
        ripple_horizon=8,
    )


def _classify_poisoner(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Slipped death into the water",
        tags=["authored", "dark_crime", "poison", "mass_violence", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-46.0, ov["force_caught"]),
        impacts={"mental_stability": -22.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "mass_poisoning", severity=0.95, caught_p=0.5,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.45),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=10,
    )


def _classify_hitman(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 350_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Took money to take a life",
        tags=["authored", "dark_crime", "hitman", "contract_killing"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-42.0, ov["force_caught"]),
        impacts={"mental_stability": -20.0, "stress_load": 0.4},
        mutations=[
            _add_crime_record(
                "contract_killing", severity=0.9, caught_p=0.45,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.35),
            _set_lifestyle("hitman"),
        ],
        ripple_horizon=10,
    )


def _classify_extortion(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 120_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Ran a tax on fear",
        tags=["authored", "dark_crime", "extortion", "racket"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-25.0, ov["force_caught"]),
        impacts={"stress_load": 0.2},
        mutations=[
            _add_crime_record(
                "extortion", severity=0.7, caught_p=0.5,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.15),
        ],
        ripple_horizon=6,
    )


def _classify_blackmail(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 80_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Held a secret like a knife",
        tags=["authored", "dark_crime", "blackmail"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-25.0, ov["force_caught"]),
        impacts={"stress_load": 0.2},
        mutations=[
            _add_crime_record(
                "blackmail", severity=0.65, caught_p=0.45,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.1),
        ],
        ripple_horizon=5,
    )


def _classify_drug_kingpin(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 10_000_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Sat at the head of the table",
        tags=["authored", "dark_crime", "cartel", "drug_lord"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-40.0, ov["force_caught"]),
        impacts={"mental_stability": -10.0, "stress_load": 0.4},
        mutations=[
            _add_crime_record(
                "drug_trafficking_command", severity=0.95, caught_p=0.55,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _seize_assets_on_caught("drug_kingpin", ov["force_caught"]),
            _bump_notoriety(0.5),
            _set_lifestyle("cartel_boss"),
        ],
        ripple_horizon=10,
    )


def _classify_gun_running(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 750_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Moved iron under the moon",
        tags=["authored", "dark_crime", "arms_dealing"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-30.0, ov["force_caught"]),
        impacts={"stress_load": 0.25},
        mutations=[
            _add_crime_record(
                "arms_trafficking", severity=0.8, caught_p=0.5,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.25),
        ],
        ripple_horizon=7,
    )


def _classify_traffic_drugs(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 400_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Crossed kilos over a hot line",
        tags=["authored", "dark_crime", "drug_trafficking"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-28.0, ov["force_caught"]),
        impacts={"stress_load": 0.25},
        mutations=[
            _add_crime_record(
                "drug_trafficking", severity=0.8, caught_p=0.5,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.2),
        ],
        ripple_horizon=6,
    )


def _classify_torture_prisoner(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Pain extracted as policy",
        tags=["authored", "dark_crime", "torture", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-38.0, ov["force_caught"]),
        impacts={"mental_stability": -22.0, "stress_load": 0.4},
        mutations=[
            _add_crime_record(
                "torture", severity=0.9, caught_p=0.3,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_mental_illness("sadism"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.25),
        ],
        ripple_horizon=9,
    )


def _classify_snuff(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Filmed a death for buyers",
        tags=["authored", "dark_crime", "snuff", "murder", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -30.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "snuff_production", severity=1.0, caught_p=0.6,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_mental_illness("antisocial_personality"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.45),
        ],
        ripple_horizon=11,
    )


def _classify_hostage(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Locked the doors with people inside",
        tags=["authored", "dark_crime", "hostage", "siege"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-30.0, ov["force_caught"]),
        impacts={"mental_stability": -10.0, "stress_load": 0.35},
        mutations=[
            _add_crime_record(
                "hostage_siege", severity=0.8, caught_p=0.85,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.3),
        ],
        ripple_horizon=7,
    )


def _classify_piracy(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    payout = ov["force_money_amount"] if ov["force_money_amount"] is not None else 450_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Black flag at the waterline",
        tags=["authored", "dark_crime", "piracy"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-28.0, ov["force_caught"]),
        impacts={"stress_load": 0.3},
        mutations=[
            _add_crime_record(
                "piracy", severity=0.8, caught_p=0.5,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+payout),
            _bump_notoriety(0.2),
            _set_location("open_sea"),
        ],
        ripple_horizon=6,
    )


def _classify_desecrate(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Disturbed the rest of the dead",
        tags=["authored", "dark_crime", "grave_robbing", "taboo"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-26.0, ov["force_caught"]),
        impacts={"mental_stability": -8.0, "stress_load": 0.2},
        mutations=[
            _add_crime_record(
                "grave_desecration", severity=0.6, caught_p=0.45,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(0.1),
            _add_paranormal_mark("grave_curse"),
        ],
        ripple_horizon=5,
    )


def _classify_genocide(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Erased a people from the rolls",
        tags=["authored", "dark_crime", "genocide", "atrocity", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -35.0, "stress_load": 0.6},
        mutations=[
            _add_crime_record(
                "genocide", severity=1.0, caught_p=0.4,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_coping_trait("haunted"),
            _add_mental_illness("ptsd"),
            _bump_notoriety(0.8),
        ],
        ripple_horizon=12,
    )


def _classify_necrophilia(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Violated the dead",
        tags=["authored", "dark_crime", "necrophilia", "taboo", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-38.0, ov["force_caught"]),
        impacts={"mental_stability": -25.0, "stress_load": 0.4},
        mutations=[
            _add_crime_record(
                "necrophilia", severity=0.85, caught_p=0.5,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_mental_illness("paraphilia"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.3),
        ],
        ripple_horizon=9,
    )


def _classify_ritual_murder(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Spilled blood by candle",
        tags=["authored", "dark_crime", "ritual_murder", "occult", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-45.0, ov["force_caught"]),
        impacts={"mental_stability": -25.0, "stress_load": 0.45},
        mutations=[
            _add_crime_record(
                "ritual_murder", severity=0.95, caught_p=0.55,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_paranormal_mark("blood_oath"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.35),
        ],
        ripple_horizon=10,
    )


def _classify_human_experiment(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Treated people like a syllabus",
        tags=["authored", "dark_crime", "human_experimentation", "atrocity", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-46.0, ov["force_caught"]),
        impacts={"mental_stability": -22.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record(
                "human_experimentation", severity=0.95, caught_p=0.45,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_mental_illness("antisocial_personality"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.45),
        ],
        ripple_horizon=11,
    )


def _classify_bioweapon(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Released the invisible storm",
        tags=["authored", "dark_crime", "bioweapon", "terror", "atrocity"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -30.0, "stress_load": 0.6},
        mutations=[
            _add_crime_record(
                "bioterror", severity=1.0, caught_p=0.6,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.85),
        ],
        ripple_horizon=12,
    )


def _classify_nuke(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Pressed a button no one should press",
        tags=["authored", "dark_crime", "nuclear", "terror", "atrocity"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-50.0, ov["force_caught"]),
        impacts={"mental_stability": -40.0, "stress_load": 0.65},
        mutations=[
            _add_crime_record(
                "nuclear_terror", severity=1.0, caught_p=0.75,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.95),
        ],
        ripple_horizon=12,
    )


# --------------------------------------------------------------------- #
# PATTERNS table — order matters; specific phrasings come first.        #
# --------------------------------------------------------------------- #


PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    # Most-specific compound phrasings first.
    (_RE_SCHOOL_SHOOTING, _classify_school_shooting),
    (_RE_KIDNAP_TORTURE, _classify_kidnap_torture),
    (_RE_KIDNAP_CHILD, _classify_kidnap_child),
    (_RE_KIDNAP_RANSOM, _classify_kidnap_ransom),
    (_RE_ARSON_INSURANCE, _classify_arson_insurance),
    (_RE_BOMB_GOV, _classify_bomb_government),
    (_RE_BOMB_PUBLIC, _classify_bomb_public),
    (_RE_DRIVE_BY, _classify_drive_by),
    (_RE_MASS_SHOOTING, _classify_mass_shooting),
    (_RE_HIJACK_PLANE, _classify_hijack_plane),
    (_RE_HIJACK_OTHER, _classify_hijack_other),
    (_RE_ORGAN_HARVEST, _classify_organ_harvest),
    (_RE_HUMAN_TRAFFIC, _classify_human_trafficking),
    (_RE_TRAFFICKING_DRUGS, _classify_traffic_drugs),
    (_RE_GUN_RUNNING, _classify_gun_running),
    (_RE_DRUG_KINGPIN, _classify_drug_kingpin),
    (_RE_SERIAL_KILLER, _classify_serial_killer),
    (_RE_HITMAN, _classify_hitman),
    (_RE_TERROR_CELL, _classify_terror_cell),
    (_RE_HATE_CRIME, _classify_hate_crime),
    (_RE_POISONER, _classify_poisoner),
    (_RE_EXTORTION, _classify_extortion),
    (_RE_BLACKMAIL, _classify_blackmail),
    (_RE_TORTURE_PRISONER, _classify_torture_prisoner),
    (_RE_HOSTAGE, _classify_hostage),
    (_RE_PIRACY, _classify_piracy),
    (_RE_DESECRATE, _classify_desecrate),
    (_RE_GENOCIDE, _classify_genocide),
    (_RE_NECROPHILIA, _classify_necrophilia),
    (_RE_RITUAL_MURDER, _classify_ritual_murder),
    (_RE_HUMAN_EXPERIMENT, _classify_human_experiment),
    (_RE_BIOWEAPON, _classify_bioweapon),
    (_RE_NUKE, _classify_nuke),
    (_RE_CANNIBALISM, _classify_cannibalism),
    (_RE_WAR_CRIMES, _classify_war_crimes),
    (_RE_SNUFF, _classify_snuff),
)


__all__ = ["PATTERNS"]
