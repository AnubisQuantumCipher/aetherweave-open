"""Mafia / organised-crime authored-action patterns.

The protagonist climbs the family — soldier, made man, capo, underboss,
boss — or burns it down by turning informant. Karma deltas skew negative
on the rise (oaths broken outside the family, blood on the books) and
swing wildly on betrayal: ratting can register as moral courage (+5) or
as a survival reflex with collateral damage. Severity skews major: the
mafia rarely deals in minor events.
"""
from __future__ import annotations

import re
from typing import Callable

from aetherweave.models import WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
    ClassifiedAction,
    Mutation,
    _add_coping_trait,
    _add_crime_record,
    _adjust_finances,
    _bump_fame,
    _karma_with_caught_penalty,
    _parse_prose_overrides,
)


def _word_re(*phrases: str) -> re.Pattern[str]:
    """Whole-word OR-match for any of the supplied phrases."""
    return re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b", re.IGNORECASE)


# --------------------------------------------------------------------- #
# Domain-specific mutation helpers.                                     #
# --------------------------------------------------------------------- #


def _bump_notoriety(amount: float) -> Mutation:
    """Shift Character.notoriety, clamped to the model's [-1, 1] range."""
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.notoriety = max(-1.0, min(1.0, prot.notoriety + amount))
    return _fn


def _set_mafia_rank(rank: str | None) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().mafia_rank = rank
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


def _add_body_mod(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.body_mods:
            prot.body_mods.append(name)
    return _fn


# --------------------------------------------------------------------- #
# Pattern regexes — order matters in PATTERNS below; specific first.    #
# --------------------------------------------------------------------- #

_RE_RICO_INDICTMENT = _word_re(
    "rico indictment", "rico charges", "federal indictment",
    "get indicted under rico", "rico case",
)
_RE_TURN_INFORMANT = _word_re(
    "turn informant", "become an informant", "rat to the fbi",
    "cooperate with the feds", "flip on the family", "snitch to the feds",
    "become a rat", "wear a wire for the feds",
    # Conjugations + idioms — "rats out" / "turns informant" hit verb-form
    # narrative prose, not just the canonical infinitive.
    "rats out", "turns informant",
)
_RE_WEAR_WIRE = _word_re(
    "wear a wire", "wired up for the meet", "go in wearing a wire",
    "wears a wire",
)
_RE_WHACK_RIVAL = _word_re(
    "whack a rival capo", "whack a rival", "whack the rival",
    "clip a rival", "clip a capo", "hit a rival capo",
    "put a contract on", "order a hit on",
    "whacks", "whacked",
)
_RE_SWIM_FISHES = _word_re(
    "swim with the fishes", "sleeps with the fishes",
    "send him to swim with the fishes", "dump the body in the river",
    "cement shoes",
)
_RE_SURVIVE_HIT = _word_re(
    "survive a hit", "survive an attempted hit", "walk away from the ambush",
    "survive the assassination attempt", "duck the bullet",
)
_RE_BECOME_BOSS = _word_re(
    "become boss", "become the boss", "take over the family",
    "crown myself boss", "become don", "become the don", "ascend to boss",
)
_RE_BECOME_UNDERBOSS = _word_re(
    "become underboss", "promoted to underboss", "made underboss",
)
_RE_RISE_TO_CAPO = _word_re(
    "rise to capo", "become a capo", "made captain", "made capo",
    "promoted to capo", "earn capo",
)
_RE_BECOME_MADE_MAN = _word_re(
    "become a made man", "get made", "made man ceremony",
    "pricked the finger", "burning saint card", "officially made",
)
_RE_JUMP_IN_GANG = _word_re(
    "get jumped into the gang", "jumped into the crew", "initiation beating",
    "earn my colors", "patched in",
)
_RE_START_TURF_WAR = _word_re(
    "start a turf war", "kick off a turf war", "spark a turf war",
    "go to war with the other family", "open warfare with the rivals",
)
_RE_LAUNDER_MONEY = _word_re(
    "launder money", "launder cash", "launder money through",
    "money laundering scheme", "wash the money through the",
)
_RE_RUN_NUMBERS = _word_re(
    "run numbers", "running numbers", "numbers racket", "bookmaking ring",
    "run the book", "take the action", "operate a sports book",
)
_RE_PROTECTION_RACKET = _word_re(
    "protection racket", "shake down the shopkeepers", "collect protection",
    "extortion racket", "squeeze the businesses",
)
_RE_HIJACK_TRUCK = _word_re(
    "hijack a truck", "knock over a truck", "score a truck job",
    "highjack the shipment", "take the truck",
    "pulls a job for",
)
_RE_FENCE_GOODS = _word_re(
    "fence stolen goods", "move hot merchandise", "off-load swag",
    "fence the jewelry", "fence the merch",
)
_RE_OMERTA_BREAK = _word_re(
    "break omerta", "violate omerta", "talk to the cops",
    "break the code of silence",
)
_RE_OMERTA_KEEP = _word_re(
    "keep omerta", "honor omerta", "say nothing on the stand",
    "take the fifth at the trial", "stay silent for the family",
)
_RE_GO_TO_MATTRESSES = _word_re(
    "go to the mattresses", "lay low in the safe house",
    "hide out in the safe house", "hole up for the war",
    "goes on the lam",
)
_RE_FAMILY_DINNER = _word_re(
    "family dinner at the social club", "sunday gravy with the family",
    "host the don for dinner", "kiss the ring",
    "takes the cannoli",
)
_RE_WITNESS_PROTECTION = _word_re(
    "enter witness protection", "into witness protection",
    "join witness protection", "go into witsec",
)


# --------------------------------------------------------------------- #
# Builders — one per pattern, in PATTERNS order below.                  #
# --------------------------------------------------------------------- #


def _classify_rico_indictment(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="The RICO papers came down",
        tags=["authored", "mafia_organised", "rico", "indictment", "law"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-5.0, ov["force_caught"]),
        impacts={"stress_load": 0.45, "mental_stability": -10.0},
        mutations=[
            _add_crime_record(
                "racketeering", severity=0.9, caught_p=0.9,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(+0.25),
            _add_coping_trait("under_indictment"),
        ],
        ripple_horizon=9,
    )


def _classify_turn_informant(text: str, world: WorldState) -> ClassifiedAction:
    # Betrayal of the oath is sometimes the only way out — net positive
    # karma for cooperating with law, but devastating socially.
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Flipped on the family",
        tags=["authored", "mafia_organised", "informant", "betrayal"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=+5.0,
        impacts={"stress_load": 0.5, "mental_stability": -8.0},
        mutations=[
            _bump_notoriety(-0.4),
            _add_coping_trait("hunted"),
            _set_lifestyle("informant"),
        ],
        ripple_horizon=10,
    )


def _classify_wear_wire(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Wore a wire to the meet",
        tags=["authored", "mafia_organised", "informant", "covert"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"stress_load": 0.4, "mental_stability": -6.0},
        mutations=[
            _add_coping_trait("paranoid"),
            _bump_notoriety(-0.2),
        ],
        ripple_horizon=7,
    )


def _classify_whack_rival(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Settled it with a bullet",
        tags=["authored", "mafia_organised", "murder", "hit"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-30.0, ov["force_caught"]),
        impacts={"mental_stability": -15.0, "stress_load": 0.35},
        mutations=[
            _add_crime_record(
                "murder_for_hire", severity=0.95, caught_p=0.4,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(+0.3),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=10,
    )


def _classify_swim_fishes(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Sent them to the river",
        tags=["authored", "mafia_organised", "murder", "disposal"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-25.0, ov["force_caught"]),
        impacts={"mental_stability": -12.0, "stress_load": 0.3},
        mutations=[
            _add_crime_record(
                "murder_disposal", severity=0.9, caught_p=0.35,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _bump_notoriety(+0.2),
        ],
        ripple_horizon=9,
    )


def _classify_survive_hit(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Walked away from the ambush",
        tags=["authored", "mafia_organised", "survival", "attempted_hit"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -12.0, "stress_load": 0.4, "mental_stability": -10.0},
        mutations=[
            _add_coping_trait("battle_scarred"),
            _add_body_mod("bullet_scar"),
            _bump_notoriety(+0.15),
            _bump_fame(0.04),
        ],
        ripple_horizon=7,
    )


def _classify_become_boss(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Crowned the new boss",
        tags=["authored", "mafia_organised", "promotion", "boss"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-8.0,
        impacts={"stress_load": 0.3, "mental_stability": +4.0},
        mutations=[
            _set_mafia_rank("boss"),
            _set_lifestyle("organized_crime"),
            _bump_notoriety(+0.35),
            _bump_fame(0.15),
            _adjust_finances(delta_savings=+500_000.0),
        ],
        ripple_horizon=10,
    )


def _classify_become_underboss(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Promoted to underboss",
        tags=["authored", "mafia_organised", "promotion", "underboss"],
        severity=SEVERITY_MAJOR,
        karma_delta=-5.0,
        impacts={"stress_load": 0.2, "mental_stability": +2.0},
        mutations=[
            _set_mafia_rank("underboss"),
            _bump_notoriety(+0.2),
            _adjust_finances(delta_savings=+200_000.0),
        ],
        ripple_horizon=7,
    )


def _classify_rise_to_capo(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Earned the captain's chair",
        tags=["authored", "mafia_organised", "promotion", "capo"],
        severity=SEVERITY_MAJOR,
        karma_delta=-3.0,
        impacts={"stress_load": 0.15, "mental_stability": +2.0},
        mutations=[
            _set_mafia_rank("capo"),
            _set_lifestyle("organized_crime"),
            _bump_notoriety(+0.15),
            _adjust_finances(delta_savings=+100_000.0),
        ],
        ripple_horizon=6,
    )


def _classify_become_made_man(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Pricked the finger, took the oath",
        tags=["authored", "mafia_organised", "ceremony", "made_man"],
        severity=SEVERITY_MAJOR,
        karma_delta=-4.0,
        impacts={"mental_stability": +5.0, "stress_load": 0.1},
        mutations=[
            _set_mafia_rank("made_man"),
            _set_lifestyle("organized_crime"),
            _bump_notoriety(+0.1),
        ],
        ripple_horizon=6,
    )


def _classify_jump_in_gang(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Took the beating, earned the crew",
        tags=["authored", "mafia_organised", "initiation", "associate"],
        severity=SEVERITY_MAJOR,
        karma_delta=-2.0,
        impacts={"vitality": -8.0, "stress_load": 0.15},
        mutations=[
            _set_mafia_rank("associate"),
            _set_lifestyle("organized_crime"),
            _bump_notoriety(+0.05),
            _add_body_mod("initiation_bruises"),
        ],
        ripple_horizon=4,
    )


def _classify_start_turf_war(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Lit the match on a turf war",
        tags=["authored", "mafia_organised", "war", "escalation"],
        severity=SEVERITY_MAJOR,
        karma_delta=-12.0,
        impacts={"stress_load": 0.35, "mental_stability": -6.0},
        mutations=[
            _bump_notoriety(+0.2),
            _add_coping_trait("paranoid"),
        ],
        ripple_horizon=8,
    )


def _classify_launder_money(text: str, world: WorldState) -> ClassifiedAction:
    # The dry-cleaner washes the take — pulls clean cash in, on the books.
    ov = _parse_prose_overrides(text)
    take = ov["force_money_amount"] if ov["force_money_amount"] is not None else 180_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Washed the take through the books",
        tags=["authored", "mafia_organised", "money_laundering", "finance"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-6.0, ov["force_caught"]),
        impacts={"stress_load": 0.15},
        mutations=[
            _add_crime_record(
                "money_laundering", severity=0.65, caught_p=0.3,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+take),
            _bump_notoriety(+0.05),
        ],
        ripple_horizon=5,
    )


def _classify_run_numbers(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    take = ov["force_money_amount"] if ov["force_money_amount"] is not None else 45_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Took the action on the street",
        tags=["authored", "mafia_organised", "gambling", "racket"],
        severity=SEVERITY_MODERATE,
        karma_delta=_karma_with_caught_penalty(-4.0, ov["force_caught"]),
        impacts={"stress_load": 0.1},
        mutations=[
            _add_crime_record(
                "illegal_gambling", severity=0.5, caught_p=0.25,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+take),
            _bump_notoriety(+0.05),
        ],
        ripple_horizon=3,
    )


def _classify_protection_racket(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    take = ov["force_money_amount"] if ov["force_money_amount"] is not None else 70_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Collected the envelope every Friday",
        tags=["authored", "mafia_organised", "extortion", "racket"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-10.0, ov["force_caught"]),
        impacts={"stress_load": 0.15},
        mutations=[
            _add_crime_record(
                "extortion", severity=0.7, caught_p=0.3,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+take),
            _bump_notoriety(+0.1),
        ],
        ripple_horizon=5,
    )


def _classify_hijack_truck(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    take = ov["force_money_amount"] if ov["force_money_amount"] is not None else 90_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Knocked over the truck",
        tags=["authored", "mafia_organised", "theft", "score"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-8.0, ov["force_caught"]),
        impacts={"stress_load": 0.15},
        mutations=[
            _add_crime_record(
                "hijacking", severity=0.6, caught_p=0.4,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+take),
        ],
        ripple_horizon=4,
    )


def _classify_fence_goods(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    take = ov["force_money_amount"] if ov["force_money_amount"] is not None else 25_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Moved the hot merchandise",
        tags=["authored", "mafia_organised", "fencing", "racket"],
        severity=SEVERITY_MODERATE,
        karma_delta=_karma_with_caught_penalty(-3.0, ov["force_caught"]),
        impacts={"stress_load": 0.08},
        mutations=[
            _add_crime_record(
                "receiving_stolen_property", severity=0.4, caught_p=0.2,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+take),
        ],
        ripple_horizon=3,
    )


def _classify_omerta_break(text: str, world: WorldState) -> ClassifiedAction:
    # Breaking omerta but NOT formally entering witness protection.
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Broke the code of silence",
        tags=["authored", "mafia_organised", "betrayal", "omerta"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"stress_load": 0.35, "mental_stability": -5.0},
        mutations=[
            _bump_notoriety(-0.3),
            _add_coping_trait("hunted"),
        ],
        ripple_horizon=8,
    )


def _classify_omerta_keep(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Took the years on the chin",
        tags=["authored", "mafia_organised", "omerta", "loyalty"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"stress_load": 0.25, "mental_stability": +2.0},
        mutations=[
            _bump_notoriety(+0.1),
            _add_coping_trait("stoic"),
        ],
        ripple_horizon=5,
    )


def _classify_go_to_mattresses(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Went to the mattresses",
        tags=["authored", "mafia_organised", "hideout", "war"],
        severity=SEVERITY_MODERATE,
        karma_delta=-1.0,
        impacts={"stress_load": 0.3, "mental_stability": -4.0},
        mutations=[
            _add_coping_trait("paranoid"),
            _add_mental_illness("acute_anxiety"),
        ],
        ripple_horizon=4,
    )


def _classify_family_dinner(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Sunday gravy at the social club",
        tags=["authored", "mafia_organised", "ceremony", "loyalty"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": +3.0, "stress_load": -0.05},
        mutations=[
            _bump_notoriety(+0.02),
        ],
        ripple_horizon=2,
    )


def _classify_witness_protection(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Vanished into witness protection",
        tags=["authored", "mafia_organised", "witsec", "betrayal"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=+4.0,
        impacts={"stress_load": 0.3, "mental_stability": -4.0},
        mutations=[
            _set_lifestyle("witness_protection"),
            _set_mafia_rank(None),  # severed
            _bump_notoriety(-0.5),
            _add_coping_trait("hunted"),
        ],
        ripple_horizon=10,
    )


# --------------------------------------------------------------------- #
# Pattern table — first match wins. Specific phrases before broad ones. #
# --------------------------------------------------------------------- #

PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    (_RE_RICO_INDICTMENT, _classify_rico_indictment),
    (_RE_WITNESS_PROTECTION, _classify_witness_protection),
    (_RE_TURN_INFORMANT, _classify_turn_informant),
    (_RE_WEAR_WIRE, _classify_wear_wire),
    (_RE_WHACK_RIVAL, _classify_whack_rival),
    (_RE_SWIM_FISHES, _classify_swim_fishes),
    (_RE_SURVIVE_HIT, _classify_survive_hit),
    (_RE_BECOME_BOSS, _classify_become_boss),
    (_RE_BECOME_UNDERBOSS, _classify_become_underboss),
    (_RE_RISE_TO_CAPO, _classify_rise_to_capo),
    (_RE_BECOME_MADE_MAN, _classify_become_made_man),
    (_RE_JUMP_IN_GANG, _classify_jump_in_gang),
    (_RE_START_TURF_WAR, _classify_start_turf_war),
    (_RE_LAUNDER_MONEY, _classify_launder_money),
    (_RE_RUN_NUMBERS, _classify_run_numbers),
    (_RE_PROTECTION_RACKET, _classify_protection_racket),
    (_RE_HIJACK_TRUCK, _classify_hijack_truck),
    (_RE_FENCE_GOODS, _classify_fence_goods),
    (_RE_OMERTA_BREAK, _classify_omerta_break),
    (_RE_OMERTA_KEEP, _classify_omerta_keep),
    (_RE_GO_TO_MATTRESSES, _classify_go_to_mattresses),
    (_RE_FAMILY_DINNER, _classify_family_dinner),
)


__all__ = ["PATTERNS"]
