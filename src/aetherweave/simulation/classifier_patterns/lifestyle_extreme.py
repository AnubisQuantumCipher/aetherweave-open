"""Lifestyle-extreme pattern catalog.

Covers radical life-path changes — enlisting, monastic vows, going
off-grid, biker-gang colors, digital-nomadism, disaster survival, war
refugee status, lottery boom-bust, vegan extremism, tiny-home living,
and gap-year world travel. These are big-cluster identity shifts that
mutate fields like ``lifestyle_path`` / ``military_service`` /
``body_mods`` / ``coping_traits`` rather than the criminal-history
ledger the chaos domains touch.

Karma deltas skew small (-5..+10) — the moral charge of these choices
is usually mild even when the life-shape change is severe.
"""
from __future__ import annotations

import re
from typing import Callable

from aetherweave.models import WorldState
from aetherweave.simulation.action_classifier import (
    ClassifiedAction,
    Mutation,
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
    _add_coping_trait,
    _adjust_finances,
    _bump_fame,
    _set_location,
)


def _word_re(*phrases: str) -> re.Pattern[str]:
    return re.compile(
        r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b",
        re.IGNORECASE,
    )


# --------------------------------------------------------------------- #
# Domain-specific mutation helpers                                      #
# --------------------------------------------------------------------- #


def _set_lifestyle(path: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().lifestyle_path = path
    return _fn


def _set_military_service(branch: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().military_service = branch
    return _fn


def _add_body_mod(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.body_mods:
            prot.body_mods.append(name)
    return _fn


def _bump_notoriety(amount: float) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.notoriety = max(-1.0, min(1.0, prot.notoriety + amount))
    return _fn


def _add_paranormal_mark(mark: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if mark not in prot.paranormal_marks:
            prot.paranormal_marks.append(mark)
    return _fn


# --------------------------------------------------------------------- #
# Regex constants — specific phrases first so they win first-match.     #
# --------------------------------------------------------------------- #

_RE_NAVY_SEAL = _word_re(
    "become a navy seal", "join the navy seals", "navy seal training", "buds training",
)
_RE_GREEN_BERET = _word_re(
    "become a green beret", "join the green berets", "special forces selection",
)
_RE_MARINE = _word_re(
    "become a marine", "join the marines", "marine corps",
)
_RE_ENLIST = _word_re(
    "enlist in the military", "enlist in the army", "enlist in the navy",
    "enlist in the air force", "join the army", "join the military",
    "join the air force", "join the coast guard",
)
_RE_WAR_REFUGEE = _word_re(
    "become a war refugee", "flee the war", "refugee from the war",
    "displaced by war", "war refugee",
)
_RE_DISASTER = _word_re(
    "survive a natural disaster", "survive a hurricane", "survive an earthquake",
    "survive a tornado", "survive the flood", "survive the wildfire",
    "survive a tsunami",
)

_RE_MONK = _word_re(
    "take monastic vows", "become a buddhist monk", "become a monk",
    "become a nun", "join a monastery", "join a convent", "take holy orders",
)
_RE_HIPPIE_COMMUNE = _word_re(
    "join a hippie commune", "join a commune", "live on a commune",
    "drop out and join a commune",
)
_RE_VEGAN_EXTREME = _word_re(
    "become a vegan extremist", "militant vegan", "vegan activist",
    "go vegan and protest", "fruitarian",
)

_RE_OFF_GRID = _word_re(
    "live off-grid", "live off grid", "go off-grid", "go off grid",
    "become a prepper", "doomsday prepper",
)
_RE_TINY_HOME = _word_re(
    "live in a tiny home", "tiny home movement", "move into a tiny house",
    "tiny house living",
)
_RE_VAN_LIFE = _word_re(
    "live in a van", "van life", "vanlife", "convert a van",
)
_RE_DIGITAL_NOMAD = _word_re(
    "live as a digital nomad", "become a digital nomad", "digital nomad lifestyle",
)
_RE_WORLD_TRAVEL = _word_re(
    "travel the world for a year", "backpack around the world",
    "gap year traveling", "round-the-world trip",
)
_RE_HOMESTEAD = _word_re(
    "start a homestead", "become a homesteader", "move to a homestead",
    "subsistence farming",
)

_RE_BIKER_GANG = _word_re(
    "join a biker gang", "get my colors", "patch into the club",
    "ride with the outlaws",
)
_RE_FOREIGN_LEGION = _word_re(
    "join the french foreign legion", "enlist in the foreign legion",
    "foreign legion",
)
_RE_MERCENARY = _word_re(
    "become a mercenary", "work as a mercenary", "private military contractor",
)

_RE_LOTTERY_BUST = _word_re(
    "win the lottery and lose it all in a year",
    "blow the lottery winnings", "lottery curse",
)

_RE_FULL_BODY_TATTOO = _word_re(
    "get a full-body tattoo", "full body tattoo", "tattoo my whole body",
    "covered in tattoos",
)


# --------------------------------------------------------------------- #
# Builders — one per pattern. Each returns a ClassifiedAction.          #
# --------------------------------------------------------------------- #


def _classify_navy_seal(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Earned the trident",
        tags=["authored", "lifestyle_extreme", "military", "elite", "navy_seal"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"vitality": +5.0, "stress_load": 0.25, "mental_stability": +2.0},
        mutations=[
            _set_military_service("us_navy_seal"),
            _set_lifestyle("elite_military"),
            _add_coping_trait("hardened"),
        ],
        ripple_horizon=6,
    )


def _classify_green_beret(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Won the green beret",
        tags=["authored", "lifestyle_extreme", "military", "elite", "green_beret"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"vitality": +4.0, "stress_load": 0.25, "mental_stability": +2.0},
        mutations=[
            _set_military_service("us_army_sf"),
            _set_lifestyle("elite_military"),
            _add_coping_trait("hardened"),
        ],
        ripple_horizon=6,
    )


def _classify_marine(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Shipped out to Parris Island",
        tags=["authored", "lifestyle_extreme", "military", "marine"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"vitality": +3.0, "stress_load": 0.2},
        mutations=[
            _set_military_service("usmc"),
            _set_lifestyle("military"),
            _add_coping_trait("disciplined"),
        ],
        ripple_horizon=5,
    )


def _classify_enlist(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Swore the enlistment oath",
        tags=["authored", "lifestyle_extreme", "military", "enlist"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"vitality": +2.0, "stress_load": 0.15},
        mutations=[
            _set_military_service("us_armed_forces"),
            _set_lifestyle("military"),
            _add_coping_trait("disciplined"),
        ],
        ripple_horizon=5,
    )


def _classify_war_refugee(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="Crossed the border with what could be carried",
        tags=["authored", "lifestyle_extreme", "refugee", "displacement", "trauma"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -8.0, "mental_stability": -10.0, "stress_load": 0.4},
        mutations=[
            _set_lifestyle("refugee"),
            _set_location("refugee_camp"),
            _add_coping_trait("displaced"),
            _adjust_finances(delta_savings=-1_000_000_000.0),  # carries nothing
        ],
        ripple_horizon=8,
    )


def _classify_disaster(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="Walked out of the wreckage",
        tags=["authored", "lifestyle_extreme", "disaster", "survival", "trauma"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -6.0, "mental_stability": -4.0, "stress_load": 0.3},
        mutations=[_add_coping_trait("disaster_survivor")],
        ripple_horizon=5,
    )


def _classify_monk(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Took the vows",
        tags=["authored", "lifestyle_extreme", "monastic", "renunciation", "spiritual"],
        severity=SEVERITY_MAJOR,
        karma_delta=+8.0,
        impacts={"mental_stability": +10.0, "stress_load": -0.2},
        mutations=[
            _set_lifestyle("monastic"),
            _adjust_finances(delta_savings=-1_000_000_000.0),  # vow of poverty
            _add_coping_trait("contemplative"),
        ],
        ripple_horizon=8,
    )


def _classify_hippie_commune(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Dropped out, moved to the commune",
        tags=["authored", "lifestyle_extreme", "commune", "counterculture"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"mental_stability": +5.0, "stress_load": -0.15},
        mutations=[
            _set_lifestyle("commune"),
            _set_location("commune"),
            _add_coping_trait("communal"),
        ],
        ripple_horizon=5,
    )


def _classify_vegan_extreme(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Took the cause to the street",
        tags=["authored", "lifestyle_extreme", "vegan", "activist"],
        severity=SEVERITY_MODERATE,
        karma_delta=+2.0,
        impacts={"mental_stability": -1.0, "stress_load": 0.1},
        mutations=[
            _set_lifestyle("vegan_extremist"),
            _bump_fame(0.03),
        ],
        ripple_horizon=3,
    )


def _classify_off_grid(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Pulled the plug, went off-grid",
        tags=["authored", "lifestyle_extreme", "off_grid", "prepper"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": +2.0, "stress_load": -0.05},
        mutations=[
            _set_lifestyle("off_grid"),
            _set_location("off_grid_cabin"),
            _add_coping_trait("self_reliant"),
        ],
        ripple_horizon=4,
    )


def _classify_tiny_home(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Downsized into 200 square feet",
        tags=["authored", "lifestyle_extreme", "tiny_home", "minimalism"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": +2.0, "stress_load": -0.1},
        mutations=[
            _set_lifestyle("tiny_home"),
            _adjust_finances(delta_savings=-40_000.0),
        ],
        ripple_horizon=2,
    )


def _classify_van_life(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Built out the van, took the wheel",
        tags=["authored", "lifestyle_extreme", "van_life", "nomadic"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": +3.0, "stress_load": -0.05},
        mutations=[
            _set_lifestyle("van_life"),
            _set_location("the_road"),
            _adjust_finances(delta_savings=-25_000.0),
        ],
        ripple_horizon=2,
    )


def _classify_digital_nomad(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Closed the lease, opened the laptop anywhere",
        tags=["authored", "lifestyle_extreme", "digital_nomad", "remote"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": +2.0, "stress_load": -0.05},
        mutations=[
            _set_lifestyle("digital_nomad"),
            _set_location("abroad"),
        ],
        ripple_horizon=3,
    )


def _classify_world_travel(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="A year on the road, no return ticket",
        tags=["authored", "lifestyle_extreme", "travel", "gap_year"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": +4.0, "stress_load": -0.1},
        mutations=[
            _set_lifestyle("world_traveler"),
            _set_location("traveling"),
            _adjust_finances(delta_savings=-30_000.0),
        ],
        ripple_horizon=2,
    )


def _classify_homestead(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="decision",
        title="Broke ground on the homestead",
        tags=["authored", "lifestyle_extreme", "homestead", "rural"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"vitality": +2.0, "mental_stability": +3.0, "stress_load": -0.05},
        mutations=[
            _set_lifestyle("homestead"),
            _set_location("homestead"),
            _add_coping_trait("self_reliant"),
        ],
        ripple_horizon=4,
    )


def _classify_biker_gang(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Got the colors",
        tags=["authored", "lifestyle_extreme", "biker", "outlaw"],
        severity=SEVERITY_MAJOR,
        karma_delta=-4.0,
        impacts={"mental_stability": -1.0, "stress_load": 0.15},
        mutations=[
            _set_lifestyle("outlaw_biker"),
            _add_body_mod("club_tattoo"),
            _bump_notoriety(0.2),
        ],
        ripple_horizon=5,
    )


def _classify_foreign_legion(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Signed five years, no questions asked",
        tags=["authored", "lifestyle_extreme", "military", "foreign_legion"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": +2.0, "stress_load": 0.3, "mental_stability": -2.0},
        mutations=[
            _set_military_service("french_foreign_legion"),
            _set_lifestyle("legionnaire"),
            _add_coping_trait("hardened"),
        ],
        ripple_horizon=6,
    )


def _classify_mercenary(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Took the contract",
        tags=["authored", "lifestyle_extreme", "mercenary", "pmc"],
        severity=SEVERITY_MAJOR,
        karma_delta=-5.0,
        impacts={"stress_load": 0.3, "mental_stability": -4.0},
        mutations=[
            _set_lifestyle("mercenary"),
            _adjust_finances(delta_savings=+200_000.0),
            _bump_notoriety(0.15),
            _add_coping_trait("hardened"),
        ],
        ripple_horizon=6,
    )


def _classify_lottery_bust(text: str, world: WorldState) -> ClassifiedAction:
    # WHY: bridge windfall + boom-bust in a single beat — score the
    # money in then drain it back out in the same action so the year
    # closes worse than it started.
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Hit it big, then hit the bottom",
        tags=["authored", "lifestyle_extreme", "lottery", "boom_bust"],
        severity=SEVERITY_MAJOR,
        karma_delta=-2.0,
        impacts={"mental_stability": -8.0, "stress_load": 0.3},
        mutations=[
            _adjust_finances(delta_savings=+5_000_000.0),
            _adjust_finances(delta_savings=-1_000_000_000.0),  # clamp to 0
            _bump_fame(0.15),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=6,
    )


def _classify_full_body_tattoo(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The skin became the story",
        tags=["authored", "lifestyle_extreme", "body_mod", "tattoo"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": +1.0, "stress_load": 0.05},
        mutations=[
            _add_body_mod("full_body_tattoo"),
            _adjust_finances(delta_savings=-15_000.0),
        ],
        ripple_horizon=2,
    )


# --------------------------------------------------------------------- #
# Pattern table — first match wins. More specific phrases before        #
# broader ones (e.g. "navy seal" before "enlist"; "lottery bust" before #
# the bare-lottery pattern in the main classifier).                     #
# --------------------------------------------------------------------- #


PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    (_RE_NAVY_SEAL, _classify_navy_seal),
    (_RE_GREEN_BERET, _classify_green_beret),
    (_RE_FOREIGN_LEGION, _classify_foreign_legion),
    (_RE_MARINE, _classify_marine),
    (_RE_MERCENARY, _classify_mercenary),
    (_RE_ENLIST, _classify_enlist),
    (_RE_WAR_REFUGEE, _classify_war_refugee),
    (_RE_DISASTER, _classify_disaster),
    (_RE_MONK, _classify_monk),
    (_RE_HIPPIE_COMMUNE, _classify_hippie_commune),
    (_RE_VEGAN_EXTREME, _classify_vegan_extreme),
    (_RE_LOTTERY_BUST, _classify_lottery_bust),
    (_RE_OFF_GRID, _classify_off_grid),
    (_RE_TINY_HOME, _classify_tiny_home),
    (_RE_VAN_LIFE, _classify_van_life),
    (_RE_DIGITAL_NOMAD, _classify_digital_nomad),
    (_RE_WORLD_TRAVEL, _classify_world_travel),
    (_RE_HOMESTEAD, _classify_homestead),
    (_RE_BIKER_GANG, _classify_biker_gang),
    (_RE_FULL_BODY_TATTOO, _classify_full_body_tattoo),
)


__all__ = ["PATTERNS"]
