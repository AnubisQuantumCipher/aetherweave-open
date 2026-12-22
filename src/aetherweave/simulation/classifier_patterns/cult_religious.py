"""Cult / religious authored-action patterns.

Matches free-text phrases like "found my own religion", "drink the
kool-aid", "declare myself the messiah", "lead a pilgrimage", "speak
in tongues", "launch a holy war". Each builder ships concrete world
mutations — cult_followers counts, paranormal_marks, religion_id,
mental_illnesses, notoriety, fame, finances, etc. — so authored
spiritual moves leave durable footprints on the world.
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
    _kill_protagonist,
    _set_location,
)


def _word_re(*phrases: str) -> re.Pattern[str]:
    """Whole-word OR-match over the supplied phrases (case-insensitive)."""
    return re.compile(
        r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b",
        re.IGNORECASE,
    )


# --------------------------------------------------------------------- #
# Domain-specific mutation helpers — these touch Character fields that  #
# the generic helpers in action_classifier.py don't cover (notoriety,   #
# cult_followers, religion_id, paranormal_marks, mental_illnesses).     #
# --------------------------------------------------------------------- #


def _bump_notoriety(amount: float) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.notoriety = max(-1.0, min(1.0, prot.notoriety + amount))
    return _fn


def _set_religion(rid: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().religion_id = rid
    return _fn


def _clear_religion() -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().religion_id = None
    return _fn


def _add_cult_followers(delta: int) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.cult_followers = max(0, min(10_000_000, prot.cult_followers + delta))
    return _fn


def _add_paranormal_mark(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.paranormal_marks:
            prot.paranormal_marks.append(name)
    return _fn


def _add_mental_illness(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.mental_illnesses:
            prot.mental_illnesses.append(name)
    return _fn


def _set_lifestyle(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().lifestyle_path = name
    return _fn


# --------------------------------------------------------------------- #
# Regex constants — order in PATTERNS is the priority order. Put very   #
# specific phrases (kool-aid, messiah) before broad ones (start cult).  #
# --------------------------------------------------------------------- #

_RE_KOOL_AID = _word_re(
    "drink the kool-aid", "drink the kool aid", "drink kool-aid",
    "jonestown", "mass suicide",
)
_RE_MARTYRDOM = _word_re(
    "martyrdom", "die for the faith", "die for my faith",
    "martyr myself", "self-immolate", "burn for the faith",
)
_RE_MESSIAH = _word_re(
    "declare myself the messiah", "i am the messiah", "i am the chosen one",
    "anoint myself", "claim divinity", "declare myself god",
)
_RE_HOLY_WAR = _word_re(
    "holy war", "crusade", "jihad", "inquisition", "religious war",
)
_RE_FOUND_RELIGION = _word_re(
    "found my own religion", "start my own religion", "found a religion",
    "start a cult", "become a cult leader", "found a cult", "start a sect",
)
_RE_MASS_WEDDING = _word_re(
    "mass wedding", "mass wedding ceremony", "moonie wedding",
    "marry off my followers", "blessing ceremony",
)
_RE_BAPTIZE = _word_re(
    "baptize 1000", "baptize a thousand", "mass baptism",
    "baptize the masses", "revival baptism",
)
_RE_PILGRIMAGE = _word_re(
    "go on a pilgrimage", "lead a pilgrimage", "make the hajj",
    "walk the camino", "pilgrimage to mecca", "pilgrimage to jerusalem",
    "pilgrimage to varanasi", "pilgrimage to lourdes",
)
_RE_VISION = _word_re(
    "receive a vision", "have a vision", "see god",
    "divine revelation", "prophetic dream", "vision from god",
)
_RE_TONGUES = _word_re(
    "speak in tongues", "glossolalia", "spirit-filled",
)
_RE_STIGMATA = _word_re(
    "receive the stigmata", "the stigmata", "stigmata appear",
)
_RE_EXCOMMUNICATE = _word_re(
    "get excommunicated", "excommunicated", "shunned by the church",
    "anathema", "defrocked",
)
_RE_HERESY = _word_re(
    "commit heresy", "preach heresy", "deny the trinity",
    "burn the holy book", "blaspheme",
)
_RE_LEAVE_RELIGION = _word_re(
    "leave my religion", "leave the church", "renounce my faith",
    "deconvert", "lose my faith", "apostasy", "leave the faith",
)
_RE_CONVERT = _word_re(
    "convert to", "find religion", "find god", "born again",
    "embrace the faith", "join the church", "take vows",
)
_RE_MONASTERY = _word_re(
    "enter a monastery", "become a monk", "become a nun",
    "join a convent", "take holy orders", "join a monastery",
)
_RE_EXORCISM = _word_re(
    "perform an exorcism", "cast out demons", "exorcise",
    "drive out the devil",
)
_RE_TITHE = _word_re(
    "tithe to the church", "give a tithe", "donate to the church",
    "fund the temple",
)
_RE_FAITH_HEAL = _word_re(
    "faith heal", "lay hands on the sick", "heal by faith",
    "miracle healing",
)
_RE_BUILD_TEMPLE = _word_re(
    "build a temple", "build a church", "consecrate a shrine",
    "raise a cathedral", "build a mosque",
)
_RE_DOOMSDAY = _word_re(
    "predict the end times", "predict the apocalypse", "doomsday cult",
    "the rapture is coming", "name the date of the end",
)


# --------------------------------------------------------------------- #
# Builder functions — each returns a ClassifiedAction.                  #
# --------------------------------------------------------------------- #


def _classify_kool_aid(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="The cup was passed",
        tags=["authored", "cult_religious", "cult", "mass_death", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-40.0,
        impacts={"mental_stability": -30.0, "stress_load": 0.5, "vitality": -100.0},
        mutations=[
            _add_crime_record("mass_homicide", severity=1.0, caught_p=0.95),
            _kill_protagonist(),
        ],
        ripple_horizon=10,
    )


def _classify_martyrdom(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Gave the body to the faith",
        tags=["authored", "cult_religious", "martyr", "death"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=+5.0,
        impacts={"vitality": -100.0, "mental_stability": -10.0},
        mutations=[
            _kill_protagonist(),
            _bump_fame(0.3),
            _add_paranormal_mark("martyr"),
        ],
        ripple_horizon=10,
    )


def _classify_messiah(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Claimed the throne of heaven",
        tags=["authored", "cult_religious", "messianic", "delusion"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-20.0,
        impacts={"mental_stability": -15.0, "stress_load": 0.3},
        mutations=[
            _add_mental_illness("messianic_delusion"),
            _bump_notoriety(+0.4),
            _add_cult_followers(500),
            _add_paranormal_mark("self_proclaimed_divine"),
        ],
        ripple_horizon=10,
    )


def _classify_holy_war(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Drew the sword for the faith",
        tags=["authored", "cult_religious", "violence", "ideology"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-30.0,
        impacts={"mental_stability": -10.0, "stress_load": 0.4},
        mutations=[
            _add_crime_record("incitement_violence", severity=0.85, caught_p=0.4),
            _bump_notoriety(+0.5),
            _bump_fame(0.2),
        ],
        ripple_horizon=10,
    )


def _classify_found_religion(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Lit the first candle of a new faith",
        tags=["authored", "cult_religious", "founder", "cult"],
        severity=SEVERITY_MAJOR,
        karma_delta=-3.0,
        impacts={"stress_load": 0.2, "mental_stability": -2.0},
        mutations=[
            _set_religion("self_founded"),
            _add_cult_followers(25),
            _bump_notoriety(+0.15),
            _bump_fame(0.05),
            _set_lifestyle("cult_leader"),
        ],
        ripple_horizon=8,
    )


def _classify_mass_wedding(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Two hundred souls said yes at once",
        tags=["authored", "cult_religious", "ceremony", "spectacle"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +3.0, "stress_load": 0.15},
        mutations=[
            _add_cult_followers(200),
            _bump_fame(0.1),
            _bump_notoriety(+0.1),
        ],
        ripple_horizon=5,
    )


def _classify_baptize(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="A thousand passed under the water",
        tags=["authored", "cult_religious", "revival", "ceremony"],
        severity=SEVERITY_MAJOR,
        karma_delta=+8.0,
        impacts={"mental_stability": +5.0},
        mutations=[
            _add_cult_followers(1000),
            _bump_fame(0.15),
        ],
        ripple_horizon=5,
    )


def _classify_pilgrimage(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Walked the long road to the holy place",
        tags=["authored", "cult_religious", "pilgrimage", "journey"],
        severity=SEVERITY_MAJOR,
        karma_delta=+6.0,
        impacts={"mental_stability": +6.0, "vitality": -3.0, "stress_load": -0.05},
        mutations=[
            _set_location("holy_site"),
            _adjust_finances(delta_savings=-3_000.0),
            _add_paranormal_mark("pilgrim"),
        ],
        ripple_horizon=0,
    )


def _classify_vision(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Something stepped through the veil",
        tags=["authored", "cult_religious", "visionary", "paranormal"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": -4.0, "stress_load": 0.15},
        mutations=[
            _add_paranormal_mark("visionary"),
            _add_mental_illness("psychotic_features"),
        ],
        ripple_horizon=6,
    )


def _classify_tongues(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The unknown tongue rose up",
        tags=["authored", "cult_religious", "ecstatic", "ritual"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": +2.0, "stress_load": -0.05},
        mutations=[
            _add_paranormal_mark("glossolalia"),
            _add_coping_trait("ecstatic_worship"),
        ],
        ripple_horizon=2,
    )


def _classify_stigmata(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The wounds opened of themselves",
        tags=["authored", "cult_religious", "stigmata", "paranormal"],
        severity=SEVERITY_MAJOR,
        karma_delta=+4.0,
        impacts={"vitality": -8.0, "mental_stability": -5.0, "stress_load": 0.2},
        mutations=[
            _add_paranormal_mark("stigmata"),
            _bump_fame(0.2),
        ],
        ripple_horizon=6,
    )


def _classify_excommunicate(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The doors of the church closed behind them",
        tags=["authored", "cult_religious", "excommunication", "rejection"],
        severity=SEVERITY_MAJOR,
        karma_delta=-2.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.2},
        mutations=[
            _clear_religion(),
            _add_coping_trait("excommunicated"),
            _bump_notoriety(+0.1),
        ],
        ripple_horizon=5,
    )


def _classify_heresy(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Spoke the unspeakable",
        tags=["authored", "cult_religious", "heresy", "blasphemy"],
        severity=SEVERITY_MAJOR,
        karma_delta=-5.0,
        impacts={"stress_load": 0.2, "mental_stability": -3.0},
        mutations=[
            _add_crime_record("blasphemy", severity=0.4, caught_p=0.3),
            _bump_notoriety(+0.2),
            _clear_religion(),
        ],
        ripple_horizon=5,
    )


def _classify_leave_religion(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Set the old prayers down",
        tags=["authored", "cult_religious", "apostasy", "deconversion"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -3.0, "stress_load": 0.1},
        mutations=[
            _clear_religion(),
            _add_coping_trait("deconverted"),
        ],
        ripple_horizon=0,
    )


def _classify_convert(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Knelt at a new altar",
        tags=["authored", "cult_religious", "conversion"],
        severity=SEVERITY_MODERATE,
        karma_delta=+2.0,
        impacts={"mental_stability": +4.0, "stress_load": -0.05},
        mutations=[
            _set_religion("convert"),
            _add_coping_trait("converted"),
        ],
        ripple_horizon=3,
    )


def _classify_monastery(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Took the cloister",
        tags=["authored", "cult_religious", "monastic", "vows"],
        severity=SEVERITY_MAJOR,
        karma_delta=+5.0,
        impacts={"mental_stability": +6.0, "stress_load": -0.1},
        mutations=[
            _set_religion("monastic"),
            _set_lifestyle("monastic"),
            _set_location("monastery"),
            _adjust_finances(delta_savings=-50_000.0),
        ],
        ripple_horizon=0,
    )


def _classify_exorcism(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Wrestled with something not of this world",
        tags=["authored", "cult_religious", "exorcism", "paranormal"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"mental_stability": -8.0, "stress_load": 0.3, "vitality": -4.0},
        mutations=[
            _add_paranormal_mark("exorcist"),
            _bump_fame(0.05),
        ],
        ripple_horizon=4,
    )


def _classify_tithe(text: str, world: WorldState) -> ClassifiedAction:
    prot = world.protagonist()
    give = max(1_000.0, prot.finances.liquid_savings * 0.10)
    return ClassifiedAction(
        description=text,
        category="social",
        title="A tenth back to the altar",
        tags=["authored", "cult_religious", "tithe", "altruism"],
        severity=SEVERITY_MODERATE,
        karma_delta=+4.0,
        impacts={"mental_stability": +2.0, "stress_load": -0.03},
        mutations=[_adjust_finances(delta_savings=-give)],
        ripple_horizon=2,
    )


def _classify_faith_heal(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The sick rose from the cot",
        tags=["authored", "cult_religious", "healer", "spectacle"],
        severity=SEVERITY_MAJOR,
        karma_delta=+6.0,
        impacts={"mental_stability": +4.0},
        mutations=[
            _add_paranormal_mark("faith_healer"),
            _bump_fame(0.15),
            _add_cult_followers(50),
        ],
        ripple_horizon=5,
    )


def _classify_build_temple(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="Laid stone on stone for the holy",
        tags=["authored", "cult_religious", "edifice", "legacy"],
        severity=SEVERITY_MAJOR,
        karma_delta=+5.0,
        impacts={"stress_load": 0.15, "mental_stability": +3.0},
        mutations=[
            _adjust_finances(delta_savings=-500_000.0),
            _bump_fame(0.1),
            _add_cult_followers(100),
        ],
        ripple_horizon=8,
    )


def _classify_doomsday(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Named the date the world would end",
        tags=["authored", "cult_religious", "apocalyptic", "delusion"],
        severity=SEVERITY_MAJOR,
        karma_delta=-8.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.25},
        mutations=[
            _add_mental_illness("apocalyptic_delusion"),
            _bump_notoriety(+0.25),
            _add_cult_followers(150),
            _set_lifestyle("doomsday_prophet"),
        ],
        ripple_horizon=6,
    )


# --------------------------------------------------------------------- #
# Public PATTERNS table — first match wins. Specific phrases (kool-aid, #
# messiah) come BEFORE broad ones (found a religion) so the catalog    #
# stays accurate when the same text mentions multiple themes.           #
# --------------------------------------------------------------------- #


PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    (_RE_KOOL_AID, _classify_kool_aid),
    (_RE_MARTYRDOM, _classify_martyrdom),
    (_RE_MESSIAH, _classify_messiah),
    (_RE_HOLY_WAR, _classify_holy_war),
    (_RE_DOOMSDAY, _classify_doomsday),
    (_RE_MASS_WEDDING, _classify_mass_wedding),
    (_RE_BAPTIZE, _classify_baptize),
    (_RE_FOUND_RELIGION, _classify_found_religion),
    (_RE_PILGRIMAGE, _classify_pilgrimage),
    (_RE_STIGMATA, _classify_stigmata),
    (_RE_VISION, _classify_vision),
    (_RE_TONGUES, _classify_tongues),
    (_RE_EXORCISM, _classify_exorcism),
    (_RE_FAITH_HEAL, _classify_faith_heal),
    (_RE_BUILD_TEMPLE, _classify_build_temple),
    (_RE_MONASTERY, _classify_monastery),
    (_RE_EXCOMMUNICATE, _classify_excommunicate),
    (_RE_HERESY, _classify_heresy),
    (_RE_LEAVE_RELIGION, _classify_leave_religion),
    (_RE_CONVERT, _classify_convert),
    (_RE_TITHE, _classify_tithe),
)


__all__ = ["PATTERNS"]
