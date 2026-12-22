"""Pattern catalog for adult/messy relationship authored actions.

Covers infidelity, sex work, kink, custody, abandonment patterns —
the murky middle ground between virtuous family choices (handled in
the main classifier) and outright crime. Karma deltas skew -25..+5;
severities skew moderate-to-major.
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
    SEVERITY_MINOR,
    SEVERITY_MODERATE,
    _add_coping_trait,
    _add_crime_record,
    _adjust_finances,
    _bump_fame,
)


def _word_re(*phrases: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b", re.IGNORECASE)


# --------------------------------------------------------------------- #
# Domain-specific mutation helpers                                      #
# --------------------------------------------------------------------- #


def _bump_notoriety(amount: float) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.notoriety = max(-1.0, min(1.0, prot.notoriety + amount))
    return _fn


def _set_lifestyle(path: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().lifestyle_path = path
    return _fn


def _add_mental_illness(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.mental_illnesses:
            prot.mental_illnesses.append(name)
    return _fn


# --------------------------------------------------------------------- #
# Regex patterns — specific phrases first, broader fallbacks last.      #
# --------------------------------------------------------------------- #

_RE_FRIEND_SPOUSE = _word_re(
    "sleep with my best friend's spouse",
    "sleep with my best friends spouse",
    "sleep with my best friend's wife",
    "sleep with my best friend's husband",
    "affair with my best friend's partner",
    "affair with my best friends spouse",
)

_RE_MARRIED_COWORKER = _word_re(
    "sleep with a married coworker",
    "affair with a married coworker",
    "sleep with my married coworker",
    "office affair with a married",
)

_RE_ONE_NIGHT = _word_re(
    "one-night stand",
    "one night stand",
    "hook up at the bar",
    "hookup at the bar",
    "hooks up",
    "hooked up",
)

_RE_THREESOME = _word_re(
    "have a threesome",
    "threesome",
    "have a foursome",
    "group sex",
)

_RE_OPEN_REL = _word_re(
    "open relationship",
    "polyamorous",
    "polyamory",
    "go poly",
    "non-monogamous",
    "ethical non-monogamy",
)

_RE_ONLYFANS = _word_re(
    "start an onlyfans",
    "start onlyfans",
    "open an onlyfans",
    "launch an onlyfans",
    "do sex work",
    "become a sex worker",
    "camgirl",
    "camboy",
    "escort work",
)

_RE_SEXT_BOSS = _word_re(
    "sext my boss",
    "sext the boss",
    "send nudes to my boss",
    "send nudes to the boss",
)

_RE_LEAK_TAPE = _word_re(
    "leak my own sex tape",
    "leak my sex tape",
    "release my sex tape",
    "drop a sex tape",
)

_RE_REVENGE_PORN = _word_re(
    "leak their nudes",
    "post revenge porn",
    "revenge porn",
    "leak my ex's nudes",
    "leak my exs nudes",
)

_RE_CAUGHT_CHEATING = _word_re(
    "get caught cheating",
    "caught cheating",
    "caught in the affair",
    "spouse catches me cheating",
    "partner catches me cheating",
)

_RE_CHEAT_PARTNER = _word_re(
    "cheat on my partner",
    "cheat on my wife",
    "cheat on my husband",
    "cheat on my spouse",
    "have an affair",
    "start an affair",
    # Verb-conjugation + possessive-agnostic phrasings — narration uses
    # third-person and bare-form constructions ("they cheat on their
    # partner") that the original possessive-pronoun-bound matchers miss.
    "cheats on",
    "cheated on",
    "cheat on",
    "has an affair",
    "sleeps with",
    "slept with",
    # "beds" alone matches the noun ("the beds were made"); require a
    # determiner immediately after so it captures the verb usage only.
    "beds the", "beds a", "beds her", "beds his",
)

_RE_SERIAL_CHEATER = _word_re(
    "serial cheater",
    "chronic cheater",
    "habitual cheater",
)

_RE_ABANDON_FAMILY = _word_re(
    "abandon the family and start over",
    "abandon my family and start over",
    "ditch the family and start over",
    "walk out and start over",
    "leave the family and disappear",
)

_RE_GHOST_PARTNER = _word_re(
    "ghost my partner",
    "ghost my spouse",
    "ghost my husband",
    "ghost my wife",
    "ghost my girlfriend",
    "ghost my boyfriend",
)

_RE_KIDNAP_KIDS = _word_re(
    "kidnap my own kids",
    "kidnap my kids in the custody",
    "kidnap my children in the custody",
    "abduct my own kids",
    "snatch my kids in the custody",
)

_RE_CUSTODY_FIGHT = _word_re(
    "fight for custody",
    "custody battle",
    "sue for custody",
    "petition for sole custody",
    "go to court for custody",
)

_RE_PAY_CHILD_SUPPORT = _word_re(
    "pay child support",
    "start paying child support",
    "honor child support",
    "settle child support",
)

_RE_DODGE_CHILD_SUPPORT = _word_re(
    "dodge child support",
    "skip out on child support",
    "stop paying child support",
    "deadbeat parent",
    "evade child support",
)

_RE_PROPOSE = _word_re(
    "propose to my partner",
    "propose to my girlfriend",
    "propose to my boyfriend",
    "get engaged",
    "engagement ring",
)

_RE_FAKE_PREGNANCY = _word_re(
    "fake a pregnancy",
    "fake my pregnancy",
    "lie about being pregnant",
)

_RE_SECRET_KID = _word_re(
    "have a secret love child",
    "secret love child",
    "secret baby",
    "hidden child",
    "lovechild appears",
)

_RE_PATERNITY_TEST = _word_re(
    "demand a paternity test",
    "take a paternity test",
    "paternity test reveals",
    "paternity drama",
)

_RE_PRENUP = _word_re(
    "sign a prenup",
    "get a prenup",
    "demand a prenup",
    "prenuptial agreement",
)

_RE_TRIAL_SEPARATION = _word_re(
    "trial separation",
    "take a break from my marriage",
    "separate from my spouse",
    "marriage on pause",
)

_RE_KINK_COMMUNITY = _word_re(
    "join the kink community",
    "join the bdsm scene",
    "explore kink",
    "embrace my kinks",
    "enter the kink scene",
)

_RE_SWINGER_CLUB = _word_re(
    "join a swingers club",
    "go to a swingers club",
    "join the swingers",
    "swinging lifestyle",
    "wife swapping",
)

_RE_DATING_APP_SPREE = _word_re(
    "go on a dating app spree",
    "dating app marathon",
    "tinder spree",
    "hinge spree",
    "swipe through hundreds",
)

_RE_HONEY_TRAP = _word_re(
    "set a honey trap",
    "honey trap my partner",
    "honeytrap the cheater",
    "catfish my own partner",
)

_RE_REKINDLE_EX = _word_re(
    "rekindle with my ex",
    "get back with my ex",
    "reconcile with my ex",
    "second chance with my ex",
)

_RE_RECONCILE_SPOUSE = _word_re(
    "reconcile with my spouse",
    "save the marriage",
    "couples counseling works",
    "marriage counseling pays off",
)

_RE_DV_CALL_COPS = _word_re(
    "call the cops on my abuser",
    "report my partner for abuse",
    "press charges against my abuser",
    "flee the abuser",
    "escape my abuser",
)


# --------------------------------------------------------------------- #
# Builders                                                              #
# --------------------------------------------------------------------- #


def _build_friend_spouse(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Crossed the line with a friend",
        tags=["authored", "relationships_adult", "infidelity", "betrayal"],
        severity=SEVERITY_MAJOR,
        karma_delta=-18.0,
        impacts={"mental_stability": -8.0, "stress_load": 0.25},
        mutations=[_add_coping_trait("guilt_ridden"), _bump_notoriety(0.08)],
        ripple_horizon=6,
    )


def _build_married_coworker(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Tangled with a married colleague",
        tags=["authored", "relationships_adult", "infidelity", "work"],
        severity=SEVERITY_MAJOR,
        karma_delta=-12.0,
        impacts={"mental_stability": -5.0, "stress_load": 0.2},
        mutations=[_add_coping_trait("guilt_ridden")],
        ripple_horizon=5,
    )


def _build_one_night(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="A stranger, a night, no name",
        tags=["authored", "relationships_adult", "casual"],
        severity=SEVERITY_MINOR,
        karma_delta=-1.0,
        impacts={"stress_load": 0.05},
        mutations=[],
        ripple_horizon=0,
    )


def _build_threesome(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="A third joined the bed",
        tags=["authored", "relationships_adult", "exploration"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={"stress_load": 0.05},
        mutations=[],
        ripple_horizon=0,
    )


def _build_open_rel(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Opened the relationship",
        tags=["authored", "relationships_adult", "poly", "lifestyle"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": +1.0, "stress_load": 0.1},
        mutations=[_set_lifestyle("polyamorous")],
        ripple_horizon=3,
    )


def _build_onlyfans(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Built a brand on bare skin",
        tags=["authored", "relationships_adult", "sex_work", "income"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"stress_load": 0.1},
        mutations=[
            _adjust_finances(delta_savings=+45_000.0),
            _bump_fame(0.05),
            _bump_notoriety(0.1),
            _set_lifestyle("sex_worker"),
        ],
        ripple_horizon=4,
    )


def _build_sext_boss(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Hit send on the wrong thread",
        tags=["authored", "relationships_adult", "workplace", "risk"],
        severity=SEVERITY_MODERATE,
        karma_delta=-4.0,
        impacts={"stress_load": 0.2, "mental_stability": -3.0},
        mutations=[_add_coping_trait("workplace_drama")],
        ripple_horizon=3,
    )


def _build_leak_tape(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The tape went public, on purpose",
        tags=["authored", "relationships_adult", "fame", "scandal"],
        severity=SEVERITY_MAJOR,
        karma_delta=-3.0,
        impacts={"mental_stability": -4.0, "stress_load": 0.2},
        mutations=[_bump_fame(0.25), _bump_notoriety(0.2)],
        ripple_horizon=5,
    )


def _build_revenge_porn(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Weaponized their nudes",
        tags=["authored", "relationships_adult", "crime", "harassment"],
        severity=SEVERITY_MAJOR,
        karma_delta=-22.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.3},
        mutations=[
            _add_crime_record("revenge_porn", severity=0.65, caught_p=0.55),
            _bump_notoriety(0.15),
        ],
        ripple_horizon=6,
    )


def _build_caught_cheating(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="The lie collapsed",
        tags=["authored", "relationships_adult", "infidelity", "exposure"],
        severity=SEVERITY_MAJOR,
        karma_delta=-10.0,
        impacts={"mental_stability": -10.0, "stress_load": 0.35},
        mutations=[_add_coping_trait("public_disgrace")],
        ripple_horizon=6,
    )


def _build_cheat_partner(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="A quiet betrayal",
        tags=["authored", "relationships_adult", "infidelity"],
        severity=SEVERITY_MAJOR,
        karma_delta=-12.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.2},
        mutations=[_add_coping_trait("guilt_ridden")],
        ripple_horizon=5,
    )


def _build_serial_cheater(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Made it a pattern",
        tags=["authored", "relationships_adult", "infidelity", "compulsion"],
        severity=SEVERITY_MAJOR,
        karma_delta=-20.0,
        impacts={"mental_stability": -10.0, "stress_load": 0.25},
        mutations=[
            _add_coping_trait("compulsive_infidelity"),
            _set_lifestyle("serial_cheater"),
        ],
        ripple_horizon=7,
    )


def _build_abandon_family(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Walked out and never came back",
        tags=["authored", "relationships_adult", "abandonment"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-25.0,
        impacts={"mental_stability": -12.0, "stress_load": 0.3},
        mutations=[
            _add_coping_trait("isolated"),
            _set_lifestyle("runaway"),
        ],
        ripple_horizon=8,
    )


def _build_ghost_partner(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Vanished without a word",
        tags=["authored", "relationships_adult", "abandonment", "ghosting"],
        severity=SEVERITY_MAJOR,
        karma_delta=-14.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.15},
        mutations=[_add_coping_trait("avoidant")],
        ripple_horizon=5,
    )


def _build_kidnap_kids(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Took the children and ran",
        tags=["authored", "relationships_adult", "crime", "custody"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-22.0,
        impacts={"mental_stability": -10.0, "stress_load": 0.4},
        mutations=[
            _add_crime_record("parental_abduction", severity=0.8, caught_p=0.6),
            _add_coping_trait("fugitive"),
        ],
        ripple_horizon=9,
    )


def _build_custody_fight(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="The custody fight began",
        tags=["authored", "relationships_adult", "custody", "court"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -5.0, "stress_load": 0.3},
        mutations=[_adjust_finances(delta_savings=-30_000.0)],
        ripple_horizon=5,
    )


def _build_pay_child_support(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Took responsibility",
        tags=["authored", "relationships_adult", "child_support", "duty"],
        severity=SEVERITY_MODERATE,
        karma_delta=+4.0,
        impacts={"stress_load": 0.05},
        mutations=[_adjust_finances(delta_savings=-12_000.0)],
        ripple_horizon=2,
    )


def _build_dodge_child_support(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Skipped on the kids",
        tags=["authored", "relationships_adult", "child_support", "neglect"],
        severity=SEVERITY_MAJOR,
        karma_delta=-15.0,
        impacts={"mental_stability": -4.0, "stress_load": 0.2},
        mutations=[
            _add_crime_record("child_support_evasion", severity=0.45, caught_p=0.5),
            _bump_notoriety(0.1),
        ],
        ripple_horizon=5,
    )


def _build_propose(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="On one knee",
        tags=["authored", "relationships_adult", "engagement"],
        severity=SEVERITY_MODERATE,
        karma_delta=+2.0,
        impacts={"mental_stability": +4.0, "stress_load": -0.05},
        mutations=[_adjust_finances(delta_savings=-8_000.0)],
        ripple_horizon=2,
    )


def _build_fake_pregnancy(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Built a lie around a baby",
        tags=["authored", "relationships_adult", "deception"],
        severity=SEVERITY_MAJOR,
        karma_delta=-16.0,
        impacts={"mental_stability": -8.0, "stress_load": 0.3},
        mutations=[_add_coping_trait("compulsive_liar")],
        ripple_horizon=5,
    )


def _build_secret_kid(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="A child appeared from the past",
        tags=["authored", "relationships_adult", "secret", "family"],
        severity=SEVERITY_MAJOR,
        karma_delta=-3.0,
        impacts={"mental_stability": -5.0, "stress_load": 0.25},
        mutations=[_add_coping_trait("hidden_history")],
        ripple_horizon=6,
    )


def _build_paternity_test(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="The test was demanded",
        tags=["authored", "relationships_adult", "paternity", "drama"],
        severity=SEVERITY_MODERATE,
        karma_delta=-1.0,
        impacts={"stress_load": 0.15, "mental_stability": -3.0},
        mutations=[],
        ripple_horizon=3,
    )


def _build_prenup(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Signed the prenup",
        tags=["authored", "relationships_adult", "marriage", "legal"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={"stress_load": 0.05},
        mutations=[_adjust_finances(delta_savings=-3_000.0)],
        ripple_horizon=2,
    )


def _build_trial_separation(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="A breath apart",
        tags=["authored", "relationships_adult", "separation"],
        severity=SEVERITY_MODERATE,
        karma_delta=-1.0,
        impacts={"mental_stability": -3.0, "stress_load": 0.15},
        mutations=[_add_coping_trait("ambivalent")],
        ripple_horizon=3,
    )


def _build_kink_community(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Found the scene",
        tags=["authored", "relationships_adult", "kink", "community"],
        severity=SEVERITY_MINOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +2.0, "stress_load": -0.05},
        mutations=[_set_lifestyle("kink_practitioner")],
        ripple_horizon=2,
    )


def _build_swinger_club(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Joined the lifestyle club",
        tags=["authored", "relationships_adult", "swingers", "lifestyle"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"stress_load": 0.05},
        mutations=[_set_lifestyle("swinger")],
        ripple_horizon=3,
    )


def _build_dating_app_spree(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Burned through the apps",
        tags=["authored", "relationships_adult", "dating", "burnout"],
        severity=SEVERITY_MINOR,
        karma_delta=-1.0,
        impacts={"mental_stability": -2.0, "stress_load": 0.1},
        mutations=[_add_coping_trait("dating_burnout")],
        ripple_horizon=2,
    )


def _build_honey_trap(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Set the trap and watched",
        tags=["authored", "relationships_adult", "deception", "test"],
        severity=SEVERITY_MAJOR,
        karma_delta=-8.0,
        impacts={"mental_stability": -4.0, "stress_load": 0.2},
        mutations=[_add_coping_trait("paranoid")],
        ripple_horizon=4,
    )


def _build_rekindle_ex(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Returned to old ground",
        tags=["authored", "relationships_adult", "reconciliation"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": +1.0, "stress_load": 0.05},
        mutations=[],
        ripple_horizon=3,
    )


def _build_reconcile_spouse(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="The marriage healed",
        tags=["authored", "relationships_adult", "reconciliation", "growth"],
        severity=SEVERITY_MODERATE,
        karma_delta=+5.0,
        impacts={"mental_stability": +6.0, "stress_load": -0.1},
        mutations=[],
        ripple_horizon=3,
    )


def _build_dv_call_cops(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Reported the abuser",
        tags=["authored", "relationships_adult", "abuse", "escape"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"mental_stability": -2.0, "stress_load": 0.2},
        mutations=[_add_coping_trait("survivor"), _add_mental_illness("complex_ptsd")],
        ripple_horizon=5,
    )


# --------------------------------------------------------------------- #
# Pattern table — order matters: specific phrases before broad ones so  #
# "caught cheating" doesn't fall through into "cheat on my partner".    #
# --------------------------------------------------------------------- #


PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    (_RE_FRIEND_SPOUSE, _build_friend_spouse),
    (_RE_MARRIED_COWORKER, _build_married_coworker),
    (_RE_REVENGE_PORN, _build_revenge_porn),
    (_RE_LEAK_TAPE, _build_leak_tape),
    (_RE_SEXT_BOSS, _build_sext_boss),
    (_RE_ONLYFANS, _build_onlyfans),
    (_RE_THREESOME, _build_threesome),
    (_RE_OPEN_REL, _build_open_rel),
    (_RE_ONE_NIGHT, _build_one_night),
    (_RE_CAUGHT_CHEATING, _build_caught_cheating),
    (_RE_SERIAL_CHEATER, _build_serial_cheater),
    (_RE_CHEAT_PARTNER, _build_cheat_partner),
    (_RE_ABANDON_FAMILY, _build_abandon_family),
    (_RE_GHOST_PARTNER, _build_ghost_partner),
    (_RE_KIDNAP_KIDS, _build_kidnap_kids),
    (_RE_CUSTODY_FIGHT, _build_custody_fight),
    (_RE_DODGE_CHILD_SUPPORT, _build_dodge_child_support),
    (_RE_PAY_CHILD_SUPPORT, _build_pay_child_support),
    (_RE_FAKE_PREGNANCY, _build_fake_pregnancy),
    (_RE_SECRET_KID, _build_secret_kid),
    (_RE_PATERNITY_TEST, _build_paternity_test),
    (_RE_PRENUP, _build_prenup),
    (_RE_TRIAL_SEPARATION, _build_trial_separation),
    (_RE_PROPOSE, _build_propose),
    (_RE_KINK_COMMUNITY, _build_kink_community),
    (_RE_SWINGER_CLUB, _build_swinger_club),
    (_RE_DATING_APP_SPREE, _build_dating_app_spree),
    (_RE_HONEY_TRAP, _build_honey_trap),
    (_RE_REKINDLE_EX, _build_rekindle_ex),
    (_RE_RECONCILE_SPOUSE, _build_reconcile_spouse),
    (_RE_DV_CALL_COPS, _build_dv_call_cops),
)


__all__ = ["PATTERNS"]
