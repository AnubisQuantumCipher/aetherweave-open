"""Paranormal & mythic authored-action patterns.

Covers the player's brushes with the uncanny: curses, séances, ghost
sightings, fortune-tellers, psychic awakening, devil's bargains, demonic
possession, love spells, ancient tombs, ancestor communion. These don't
shift the world's physics — but they leave **marks** on the protagonist
(paranormal_marks, mental_illnesses, body_mods, coping_traits) and the
karma needle swings hard for genuinely transgressive mythic acts
(devil pact = -30) versus quiet ones (séance = mild).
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
    _bump_fame,
)


def _word_re(*phrases: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b", re.IGNORECASE)


# --------------------------------------------------------------------- #
# Domain-specific mutation helpers                                      #
# --------------------------------------------------------------------- #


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


# --------------------------------------------------------------------- #
# Regex catalog — specific phrases first, broader later.                #
# --------------------------------------------------------------------- #

# Hard mythic bargains — the heaviest karmic price.
_RE_DEVIL_PACT = _word_re(
    "pact with the devil", "deal with the devil", "sell my soul",
    "crossroads bargain", "faustian bargain", "bargain at the crossroads",
)
_RE_DEMONIC_POSSESSION = _word_re(
    "demonic possession", "possessed by a demon", "exorcism",
    "cast out the demon", "survive a possession",
)
_RE_CURSE_ENEMY = _word_re(
    "curse my enemy", "voodoo doll", "hex someone", "lay a curse",
    "cast a curse on", "put a curse on",
)
_RE_BLOOD_RITUAL = _word_re(
    "blood ritual", "blood sacrifice", "sacrifice an animal",
    "ritual sacrifice",
)
_RE_NECROMANCY = _word_re(
    "raise the dead", "necromancy", "reanimate a corpse",
)

# Mid-tier — supernatural contact / revelation.
_RE_SEANCE = _word_re(
    "hold a séance", "hold a seance", "lead a séance", "lead a seance",
    "contact the dead", "ouija board",
)
_RE_CHANNEL_DEAD = _word_re(
    "channel the dead", "channel a spirit", "speak to the dead",
    "medium for the dead",
)
_RE_PSYCHIC_AWAKEN = _word_re(
    "psychic powers", "second sight", "the sight", "third eye opens",
    "awaken my powers", "telekinesis",
)
_RE_PROPHETIC_DREAM = _word_re(
    "prophetic dream", "vision of the future", "premonition", "dream the future",
)
_RE_LOVE_SPELL = _word_re(
    "cast a love spell", "love potion", "love charm", "binding love spell",
)
_RE_PROTECTION_RITUAL = _word_re(
    "protection ritual", "ward off evil", "salt circle", "cleanse the house",
    "smudge the house",
)
_RE_ASTRAL_PROJECTION = _word_re(
    "astral projection", "out of body experience", "leave my body",
)

# Discovery / encounter — passive brushes with the uncanny.
_RE_SEE_GHOST = _word_re(
    "see a ghost", "haunted house", "ghost in the hall", "apparition",
    "the house is haunted",
)
_RE_FORTUNE_TELLER = _word_re(
    "visit a fortune teller", "see a fortune teller", "tarot reading",
    "palm reading", "psychic reading",
)
_RE_ANCIENT_CURSE = _word_re(
    "ancient curse", "dig up a tomb", "open the sarcophagus",
    "disturb the grave", "mummy's curse",
)
_RE_ANCESTOR_COMMUNE = _word_re(
    "commune with my ancestors", "speak to my ancestors", "ancestor veneration",
    "honor my ancestors at the altar",
)
_RE_CRYPTID = _word_re(
    "see a cryptid", "encounter a bigfoot", "lake monster", "saw a chupacabra",
)
_RE_UFO = _word_re(
    "ufo sighting", "see a ufo", "alien abduction", "abducted by aliens",
)

# Sect / order memberships.
_RE_JOIN_COVEN = _word_re(
    "join a coven", "initiated into the coven", "become a witch",
)
_RE_OCCULT_LIBRARY = _word_re(
    "study the occult", "read the grimoire", "learn forbidden lore",
    "study forbidden texts",
)
_RE_PILGRIMAGE_SACRED = _word_re(
    "pilgrimage to a sacred site", "visit the oracle", "consult the oracle",
)


# --------------------------------------------------------------------- #
# Builders — one per pattern. Keep titles short, plain.                 #
# --------------------------------------------------------------------- #


def _classify_devil_pact(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="A bargain struck at the crossroads",
        tags=["authored", "paranormal_mythic", "devil_pact", "mythic"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-30.0,
        impacts={"mental_stability": -10.0, "stress_load": 0.3},
        mutations=[
            _add_paranormal_mark("devil_pact"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.2),
        ],
        ripple_horizon=10,
    )


def _classify_demonic_possession(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Something else wore the body",
        tags=["authored", "paranormal_mythic", "possession", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-5.0,
        impacts={"mental_stability": -20.0, "vitality": -10.0, "stress_load": 0.4},
        mutations=[
            _add_paranormal_mark("possessed"),
            _add_mental_illness("dissociative_episodes"),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=8,
    )


def _classify_curse_enemy(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="A curse laid on a name",
        tags=["authored", "paranormal_mythic", "curse", "malice"],
        severity=SEVERITY_MAJOR,
        karma_delta=-15.0,
        impacts={"mental_stability": -3.0, "stress_load": 0.15},
        mutations=[
            _add_paranormal_mark("hex_caster"),
            _bump_notoriety(0.1),
        ],
        ripple_horizon=5,
    )


def _classify_blood_ritual(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Blood spilled by intent",
        tags=["authored", "paranormal_mythic", "ritual", "transgression"],
        severity=SEVERITY_MAJOR,
        karma_delta=-20.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.2},
        mutations=[
            _add_paranormal_mark("blood_offering"),
            _add_coping_trait("haunted"),
            _bump_notoriety(0.15),
        ],
        ripple_horizon=6,
    )


def _classify_necromancy(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Called the dead back",
        tags=["authored", "paranormal_mythic", "necromancy", "transgression"],
        severity=SEVERITY_MAJOR,
        karma_delta=-25.0,
        impacts={"mental_stability": -12.0, "stress_load": 0.3},
        mutations=[
            _add_paranormal_mark("necromancer"),
            _add_mental_illness("waking_visions"),
        ],
        ripple_horizon=7,
    )


def _classify_seance(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The table tilted",
        tags=["authored", "paranormal_mythic", "seance"],
        severity=SEVERITY_MODERATE,
        karma_delta=-1.0,
        impacts={"mental_stability": -2.0, "stress_load": 0.05},
        mutations=[_add_paranormal_mark("touched_the_veil")],
        ripple_horizon=3,
    )


def _classify_channel_dead(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="A voice not their own",
        tags=["authored", "paranormal_mythic", "medium"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": -3.0, "stress_load": 0.1},
        mutations=[
            _add_paranormal_mark("medium"),
            _add_coping_trait("dissociative"),
        ],
        ripple_horizon=3,
    )


def _classify_psychic_awaken(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="The third eye opened",
        tags=["authored", "paranormal_mythic", "psychic", "awakening"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": -5.0, "stress_load": 0.15},
        mutations=[
            _add_paranormal_mark("psychic"),
            _add_mental_illness("intrusive_visions"),
        ],
        ripple_horizon=6,
    )


def _classify_prophetic_dream(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="A future glimpsed in sleep",
        tags=["authored", "paranormal_mythic", "prophecy"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": -1.0, "stress_load": 0.05},
        mutations=[_add_paranormal_mark("prophetic_dreamer")],
        ripple_horizon=3,
    )


def _classify_love_spell(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="A heart bound without asking",
        tags=["authored", "paranormal_mythic", "spell", "manipulation"],
        severity=SEVERITY_MODERATE,
        karma_delta=-8.0,
        impacts={"mental_stability": -2.0, "stress_load": 0.1},
        mutations=[_add_paranormal_mark("spellbinder")],
        ripple_horizon=4,
    )


def _classify_protection_ritual(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The threshold made safe",
        tags=["authored", "paranormal_mythic", "ritual", "protection"],
        severity=SEVERITY_MINOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +3.0, "stress_load": -0.05},
        mutations=[_add_paranormal_mark("warded_home")],
        ripple_horizon=2,
    )


def _classify_astral_projection(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Slipped the body for a while",
        tags=["authored", "paranormal_mythic", "astral"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": -2.0, "stress_load": 0.05},
        mutations=[
            _add_paranormal_mark("astral_traveler"),
            _add_coping_trait("dissociative"),
        ],
        ripple_horizon=3,
    )


def _classify_see_ghost(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Something stood in the doorway",
        tags=["authored", "paranormal_mythic", "ghost", "encounter"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": -4.0, "stress_load": 0.1},
        mutations=[_add_paranormal_mark("ghost_witness")],
        ripple_horizon=3,
    )


def _classify_fortune_teller(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The cards were laid out",
        tags=["authored", "paranormal_mythic", "divination"],
        severity=SEVERITY_MINOR,
        karma_delta=0.0,
        impacts={"stress_load": 0.05},
        mutations=[_add_paranormal_mark("read_by_seer")],
        ripple_horizon=2,
    )


def _classify_ancient_curse(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="The seal cracked open",
        tags=["authored", "paranormal_mythic", "ancient_curse", "transgression"],
        severity=SEVERITY_MAJOR,
        karma_delta=-10.0,
        impacts={"mental_stability": -8.0, "vitality": -3.0, "stress_load": 0.25},
        mutations=[
            _add_paranormal_mark("tomb_disturber"),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=7,
    )


def _classify_ancestor_commune(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Sat with the family before them",
        tags=["authored", "paranormal_mythic", "ancestor", "reverence"],
        severity=SEVERITY_MINOR,
        karma_delta=+3.0,
        impacts={"mental_stability": +4.0, "stress_load": -0.05},
        mutations=[_add_paranormal_mark("ancestor_kin")],
        ripple_horizon=2,
    )


def _classify_cryptid(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Something in the treeline",
        tags=["authored", "paranormal_mythic", "cryptid", "encounter"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"mental_stability": -2.0, "stress_load": 0.1},
        mutations=[
            _add_paranormal_mark("cryptid_witness"),
            _bump_fame(0.02),
        ],
        ripple_horizon=3,
    )


def _classify_ufo(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Lights moved against the stars",
        tags=["authored", "paranormal_mythic", "ufo", "encounter"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.2},
        mutations=[
            _add_paranormal_mark("ufo_witness"),
            _add_mental_illness("missing_time"),
            _bump_fame(0.03),
        ],
        ripple_horizon=5,
    )


def _classify_join_coven(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Initiated under the moon",
        tags=["authored", "paranormal_mythic", "coven", "initiation"],
        severity=SEVERITY_MAJOR,
        karma_delta=-2.0,
        impacts={"mental_stability": +1.0, "stress_load": 0.05},
        mutations=[
            _add_paranormal_mark("coven_initiate"),
            _add_body_mod("ritual_brand"),
        ],
        ripple_horizon=5,
    )


def _classify_occult_library(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Pages that should have stayed shut",
        tags=["authored", "paranormal_mythic", "occult", "study"],
        severity=SEVERITY_MODERATE,
        karma_delta=-3.0,
        impacts={"mental_stability": -4.0, "stress_load": 0.1},
        mutations=[
            _add_paranormal_mark("occult_scholar"),
            _add_coping_trait("obsessive"),
        ],
        ripple_horizon=3,
    )


def _classify_pilgrimage_sacred(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="The oracle's answer was given",
        tags=["authored", "paranormal_mythic", "pilgrimage", "oracle"],
        severity=SEVERITY_MODERATE,
        karma_delta=+4.0,
        impacts={"mental_stability": +5.0, "stress_load": -0.05},
        mutations=[_add_paranormal_mark("oracle_petitioner")],
        ripple_horizon=3,
    )


# --------------------------------------------------------------------- #
# Pattern table — first match wins. Heavy-karma patterns first so e.g.  #
# "demonic possession survived a séance" lands on possession, not on    #
# the séance branch.                                                    #
# --------------------------------------------------------------------- #


PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    (_RE_DEVIL_PACT, _classify_devil_pact),
    (_RE_DEMONIC_POSSESSION, _classify_demonic_possession),
    (_RE_NECROMANCY, _classify_necromancy),
    (_RE_BLOOD_RITUAL, _classify_blood_ritual),
    (_RE_CURSE_ENEMY, _classify_curse_enemy),
    (_RE_ANCIENT_CURSE, _classify_ancient_curse),
    (_RE_PSYCHIC_AWAKEN, _classify_psychic_awaken),
    (_RE_JOIN_COVEN, _classify_join_coven),
    (_RE_UFO, _classify_ufo),
    (_RE_LOVE_SPELL, _classify_love_spell),
    (_RE_OCCULT_LIBRARY, _classify_occult_library),
    (_RE_CHANNEL_DEAD, _classify_channel_dead),
    (_RE_SEANCE, _classify_seance),
    (_RE_ASTRAL_PROJECTION, _classify_astral_projection),
    (_RE_PROPHETIC_DREAM, _classify_prophetic_dream),
    (_RE_SEE_GHOST, _classify_see_ghost),
    (_RE_CRYPTID, _classify_cryptid),
    (_RE_PILGRIMAGE_SACRED, _classify_pilgrimage_sacred),
    (_RE_ANCESTOR_COMMUNE, _classify_ancestor_commune),
    (_RE_PROTECTION_RITUAL, _classify_protection_ritual),
    (_RE_FORTUNE_TELLER, _classify_fortune_teller),
)


__all__ = ["PATTERNS"]
