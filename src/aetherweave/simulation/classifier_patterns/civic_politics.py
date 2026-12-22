"""Civic & political authored-action patterns.

Covers electoral races, coups, revolutions, impeachment, exile, treaties,
dictatorship, party bans, electoral fraud, and the long-tail civic
gestures (rallies, op-eds, lobbying). Karma swings major-to-catastrophic
because political acts touch many lives at once.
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
    _add_crime_record,
    _adjust_finances,
    _bump_fame,
    _kill_protagonist,
    _set_location,
)


def _word_re(*phrases: str) -> re.Pattern[str]:
    """Whole-word OR-match for any of the supplied phrases."""
    return re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b", re.IGNORECASE)


# --------------------------------------------------------------------- #
# Domain-specific mutation helpers                                      #
# --------------------------------------------------------------------- #


def _bump_notoriety(amount: float) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.notoriety = max(-1.0, min(1.0, prot.notoriety + amount))
    return _fn


def _set_political(office: str | None) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().political_office = office
    return _fn


def _set_military_service(branch: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().military_service = branch
    return _fn


# --------------------------------------------------------------------- #
# Regex constants — order in PATTERNS table controls match priority.    #
# Place more specific phrasings (e.g. "dictator for life") before more  #
# general ones (e.g. "lead a revolution") so the right tier hits.       #
# --------------------------------------------------------------------- #

_RE_DICTATOR = _word_re(
    "dictator for life", "become a dictator", "seize absolute power",
    "declare myself supreme leader", "crown myself emperor",
)
_RE_COUP = _word_re(
    "military coup", "stage a coup", "overthrow the government",
    "junta takeover",
)
_RE_REVOLUTION = _word_re(
    "lead a revolution", "lead the revolution", "start a revolution",
    "armed uprising",
)
_RE_DECLARE_WAR = _word_re(
    "declare war on", "declare war against", "go to war with",
    "invade a neighboring country", "invade the neighbor",
)
_RE_PEACE_TREATY = _word_re(
    "sign a peace treaty", "broker a peace deal", "sign an armistice",
    "negotiate a ceasefire",
)
_RE_BAN_PARTY = _word_re(
    "ban an opposition party", "ban the opposition", "outlaw the opposition",
    "dissolve the opposition party",
)
_RE_ELECTORAL_FRAUD = _word_re(
    "commit electoral fraud", "rig the election", "stuff the ballot",
    "ballot stuffing", "election rigging",
)
_RE_IMPEACHED = _word_re(
    "get impeached", "face impeachment", "impeached by the senate",
    "removed from office",
)
_RE_EXILE = _word_re(
    "flee into exile", "go into exile", "self-imposed exile",
    "flee the country",
)
_RE_PARDON = _word_re(
    "pardon political enemies", "pardon a rival", "grant amnesty",
    "issue a presidential pardon", "issue a pardon",
)
_RE_PRESIDENT = _word_re(
    "become president", "win the presidency", "elected president",
    "sworn in as president",
)
_RE_SENATOR = _word_re(
    "become a senator", "win a senate seat", "elected senator",
    "sworn in as a senator",
)
_RE_GOVERNOR = _word_re(
    "become governor", "win the governorship", "elected governor",
)
_RE_MAYOR = _word_re(
    "run for mayor and win", "elected mayor", "win the mayoral race",
    "become mayor",
)
_RE_CITY_COUNCIL = _word_re(
    "run for city council", "win a council seat", "elected to council",
    "become a councilor", "become a councillor",
)
_RE_DIPLOMAT = _word_re(
    "become an ambassador", "appointed ambassador", "join the diplomatic corps",
    "take the diplomatic post",
)
_RE_JUDGE = _word_re(
    "appointed to the bench", "become a judge", "sworn in as a judge",
    "named to the supreme court",
)
_RE_LOBBYING = _word_re(
    "lobby congress", "become a lobbyist", "buy a politician",
    "bribe a senator",
)
_RE_PROTEST = _word_re(
    "organize a protest", "march on the capital", "join the protest",
    "stage a demonstration",
)
_RE_HUNGER_STRIKE = _word_re(
    "go on a hunger strike", "start a hunger strike",
)
_RE_DEFECT = _word_re(
    "defect to the other side", "switch parties", "cross the aisle",
    "change my political party",
)
_RE_ASSASSINATE = _word_re(
    "assassinate the president", "assassinate a politician",
    "shoot the dictator", "kill the prime minister", "political assassination",
)
_RE_TREASON = _word_re(
    "commit treason", "sell state secrets", "betray my country",
    "spy for a foreign power",
)
_RE_RUN_FOR_OFFICE = _word_re(
    "run for office", "throw my hat in the ring", "file my candidacy",
    "announce my campaign",
)
_RE_OP_ED = _word_re(
    "write an op-ed", "publish a manifesto", "pen a political essay",
    "publish a political tract",
)


# --------------------------------------------------------------------- #
# Pattern builders                                                      #
# --------------------------------------------------------------------- #


def _classify_dictator(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="Crowned themselves above the law",
        tags=["authored", "civic_politics", "dictator", "tyranny"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-30.0,
        impacts={"stress_load": 0.4, "mental_stability": -8.0},
        mutations=[
            _set_political("dictator"),
            _bump_notoriety(0.8),
            _bump_fame(0.6),
            _add_coping_trait("paranoid"),
        ],
        ripple_horizon=12,
    )


def _classify_coup(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="The tanks reached the palace",
        tags=["authored", "civic_politics", "coup", "violence"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-22.0,
        impacts={"stress_load": 0.5},
        mutations=[
            _add_crime_record("treason", severity=0.9, caught_p=0.5),
            _bump_notoriety(0.6),
            _set_political("junta_leader"),
        ],
        ripple_horizon=10,
    )


def _classify_revolution(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Led the people into the streets",
        tags=["authored", "civic_politics", "revolution"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-5.0,  # ambivalent — depends whose side history takes
        impacts={"stress_load": 0.4, "mental_stability": -4.0},
        mutations=[
            _bump_fame(0.5),
            _bump_notoriety(0.4),
            _add_coping_trait("revolutionary"),
        ],
        ripple_horizon=10,
    )


def _classify_declare_war(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="Sent the country to war",
        tags=["authored", "civic_politics", "war"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-28.0,
        impacts={"stress_load": 0.5, "mental_stability": -6.0},
        mutations=[
            _bump_notoriety(0.5),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=12,
    )


def _classify_peace_treaty(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="Signed the peace",
        tags=["authored", "civic_politics", "peace", "achievement"],
        severity=SEVERITY_MAJOR,
        karma_delta=+15.0,
        impacts={"mental_stability": +6.0, "stress_load": -0.1},
        mutations=[_bump_fame(0.25)],
        ripple_horizon=8,
    )


def _classify_ban_party(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="Outlawed the loyal opposition",
        tags=["authored", "civic_politics", "ban", "authoritarian"],
        severity=SEVERITY_MAJOR,
        karma_delta=-18.0,
        impacts={"stress_load": 0.2},
        mutations=[_bump_notoriety(0.35)],
        ripple_horizon=8,
    )


def _classify_electoral_fraud(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Cooked the ballot",
        tags=["authored", "civic_politics", "fraud", "election"],
        severity=SEVERITY_MAJOR,
        karma_delta=-20.0,
        impacts={"stress_load": 0.25},
        mutations=[
            _add_crime_record("electoral_fraud", severity=0.75, caught_p=0.4),
            _bump_notoriety(0.3),
        ],
        ripple_horizon=8,
    )


def _classify_impeached(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Removed from office in disgrace",
        tags=["authored", "civic_politics", "impeachment", "disgrace"],
        severity=SEVERITY_MAJOR,
        karma_delta=-6.0,
        impacts={"stress_load": 0.35, "mental_stability": -8.0},
        mutations=[
            _set_political(None),
            _bump_notoriety(0.25),
        ],
        ripple_horizon=7,
    )


def _classify_exile(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Crossed the border before dawn",
        tags=["authored", "civic_politics", "exile", "flight"],
        severity=SEVERITY_MAJOR,
        karma_delta=-1.0,
        impacts={"stress_load": 0.3, "mental_stability": -5.0},
        mutations=[
            _set_location("exile"),
            _set_political(None),
            _add_coping_trait("displaced"),
        ],
        ripple_horizon=0,  # decisions never ripple
    )


def _classify_pardon(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="Signed the pardons",
        tags=["authored", "civic_politics", "pardon", "mercy"],
        severity=SEVERITY_MAJOR,
        karma_delta=+8.0,
        impacts={"mental_stability": +2.0},
        mutations=[_bump_fame(0.1)],
        ripple_horizon=5,
    )


def _classify_president(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Took the presidential oath",
        tags=["authored", "civic_politics", "president", "achievement"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=+5.0,
        impacts={"stress_load": 0.3, "mental_stability": +4.0},
        mutations=[
            _set_political("president"),
            _bump_fame(0.5),
            _adjust_finances(delta_savings=+400_000.0),
        ],
        ripple_horizon=10,
    )


def _classify_senator(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Sworn into the upper chamber",
        tags=["authored", "civic_politics", "senator", "achievement"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"stress_load": 0.15, "mental_stability": +2.0},
        mutations=[
            _set_political("senator"),
            _bump_fame(0.25),
            _adjust_finances(delta_savings=+180_000.0),
        ],
        ripple_horizon=6,
    )


def _classify_governor(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Took the governor's mansion",
        tags=["authored", "civic_politics", "governor", "achievement"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"stress_load": 0.15, "mental_stability": +2.0},
        mutations=[
            _set_political("governor"),
            _bump_fame(0.22),
            _adjust_finances(delta_savings=+150_000.0),
        ],
        ripple_horizon=6,
    )


def _classify_mayor(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Won the mayor's office",
        tags=["authored", "civic_politics", "mayor", "achievement"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"stress_load": 0.1, "mental_stability": +2.0},
        mutations=[
            _set_political("mayor"),
            _bump_fame(0.15),
            _adjust_finances(delta_savings=+80_000.0),
        ],
        ripple_horizon=5,
    )


def _classify_city_council(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Took a seat on the council",
        tags=["authored", "civic_politics", "council", "achievement"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.5,
        impacts={"stress_load": 0.05},
        mutations=[
            _set_political("city_council"),
            _bump_fame(0.05),
        ],
        ripple_horizon=3,
    )


def _classify_diplomat(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Pinned on the diplomatic seal",
        tags=["authored", "civic_politics", "diplomat", "achievement"],
        severity=SEVERITY_MAJOR,
        karma_delta=+4.0,
        impacts={"mental_stability": +2.0, "stress_load": 0.1},
        mutations=[
            _set_political("ambassador"),
            _bump_fame(0.12),
            _adjust_finances(delta_savings=+120_000.0),
        ],
        ripple_horizon=5,
    )


def _classify_judge(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Robed and sworn in",
        tags=["authored", "civic_politics", "judge", "achievement"],
        severity=SEVERITY_MAJOR,
        karma_delta=+4.0,
        impacts={"mental_stability": +3.0},
        mutations=[
            _set_political("judge"),
            _bump_fame(0.18),
            _adjust_finances(delta_savings=+200_000.0),
        ],
        ripple_horizon=6,
    )


def _classify_lobbying(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Bought a vote",
        tags=["authored", "civic_politics", "lobbying", "corruption"],
        severity=SEVERITY_MAJOR,
        karma_delta=-12.0,
        impacts={"stress_load": 0.15},
        mutations=[
            _add_crime_record("bribery", severity=0.55, caught_p=0.3),
            _adjust_finances(delta_savings=-200_000.0),
            _bump_notoriety(0.2),
        ],
        ripple_horizon=5,
    )


def _classify_protest(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Marched in the square",
        tags=["authored", "civic_politics", "protest", "activism"],
        severity=SEVERITY_MODERATE,
        karma_delta=+3.0,
        impacts={"mental_stability": +1.0, "stress_load": 0.1},
        mutations=[_bump_fame(0.03)],
        ripple_horizon=2,
    )


def _classify_hunger_strike(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Refused food until they listened",
        tags=["authored", "civic_politics", "hunger_strike", "activism"],
        severity=SEVERITY_MAJOR,
        karma_delta=+4.0,
        impacts={"vitality": -12.0, "mental_stability": -2.0, "stress_load": 0.2},
        mutations=[
            _bump_fame(0.1),
            _add_coping_trait("zealous"),
        ],
        ripple_horizon=4,
    )


def _classify_defect(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Changed colors",
        tags=["authored", "civic_politics", "defection"],
        severity=SEVERITY_MODERATE,
        karma_delta=-2.0,
        impacts={"stress_load": 0.1},
        mutations=[_bump_notoriety(0.05)],
        ripple_horizon=0,  # decisions never ripple
    )


def _classify_assassinate(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Pulled the trigger on history",
        tags=["authored", "civic_politics", "assassination", "violence"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-30.0,
        impacts={"mental_stability": -20.0, "stress_load": 0.5},
        mutations=[
            _add_crime_record("assassination", severity=0.98, caught_p=0.75),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.9),
        ],
        ripple_horizon=12,
    )


def _classify_treason(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Sold the country whole",
        tags=["authored", "civic_politics", "treason"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-25.0,
        impacts={"stress_load": 0.35, "mental_stability": -10.0},
        mutations=[
            _add_crime_record("treason", severity=0.95, caught_p=0.6),
            _bump_notoriety(0.7),
        ],
        ripple_horizon=10,
    )


def _classify_run_for_office(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Filed the candidacy papers",
        tags=["authored", "civic_politics", "campaign"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"stress_load": 0.15},
        mutations=[
            _bump_fame(0.05),
            _adjust_finances(delta_savings=-50_000.0),
        ],
        ripple_horizon=3,
    )


def _classify_op_ed(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Put the argument in print",
        tags=["authored", "civic_politics", "op_ed", "speech"],
        severity=SEVERITY_MINOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +1.0},
        mutations=[_bump_fame(0.02)],
        ripple_horizon=2,
    )


# --------------------------------------------------------------------- #
# Pattern table — first match wins.                                     #
# More-specific phrasings (dictator-for-life, military coup) come       #
# before broader ones (run-for-office, op-ed) so the right tier hits.   #
# --------------------------------------------------------------------- #

PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    (_RE_DICTATOR, _classify_dictator),
    (_RE_ASSASSINATE, _classify_assassinate),
    (_RE_TREASON, _classify_treason),
    (_RE_COUP, _classify_coup),
    (_RE_REVOLUTION, _classify_revolution),
    (_RE_DECLARE_WAR, _classify_declare_war),
    (_RE_PEACE_TREATY, _classify_peace_treaty),
    (_RE_BAN_PARTY, _classify_ban_party),
    (_RE_ELECTORAL_FRAUD, _classify_electoral_fraud),
    (_RE_IMPEACHED, _classify_impeached),
    (_RE_EXILE, _classify_exile),
    (_RE_PARDON, _classify_pardon),
    (_RE_PRESIDENT, _classify_president),
    (_RE_SENATOR, _classify_senator),
    (_RE_GOVERNOR, _classify_governor),
    (_RE_MAYOR, _classify_mayor),
    (_RE_CITY_COUNCIL, _classify_city_council),
    (_RE_DIPLOMAT, _classify_diplomat),
    (_RE_JUDGE, _classify_judge),
    (_RE_LOBBYING, _classify_lobbying),
    (_RE_HUNGER_STRIKE, _classify_hunger_strike),
    (_RE_PROTEST, _classify_protest),
    (_RE_DEFECT, _classify_defect),
    (_RE_RUN_FOR_OFFICE, _classify_run_for_office),
    (_RE_OP_ED, _classify_op_ed),
)


__all__ = ["PATTERNS"]
