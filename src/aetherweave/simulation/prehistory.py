"""Pre-simulated world history — the world had texture before you arrived.

Dwarf Fortress's most-praised quality: you step into a world that already
has a past. At genesis, ``generate_prehistory`` deterministically builds a
backdrop that predates the protagonist:

  - HISTORICAL FIGURES — named notables from the decades before birth
    (rulers, artists, outlaws, builders, healers, generals, inventors,
    merchants), each with a one-line deed and a notability score.
  - HISTORICAL EVENTS — the civilizational weather the protagonist is
    born into the aftermath of (wars, booms, plagues, cultural movements,
    disasters, discoveries).
  - ANCESTRY — the protagonist's grandparents and great-grandparents
    (three generations back), each with a real TraitVector. One line of
    the family may descend from a notable historical figure ("old blood").

The ancestry is not just flavor: ``create_initial_world`` blends the
grandparents' traits lightly into the protagonist (heritability), so who
came before mechanically shapes who you are. Notable lineage also seeds a
small starting social-reputation edge.

Determinism: everything is a pure function of (seed, birth_year,
depth_years). A dedicated RNG stream (seed ^ constant) keeps prehistory
bit-stable even if the protagonist's own trait roll changes. No wall-clock,
no global RNG.
"""
from __future__ import annotations

import random

from aetherweave.models import TraitVector
from aetherweave.models.history import (
    Ancestor,
    HistoricalEvent,
    HistoricalFigure,
    WorldHistory,
)
from aetherweave.procedural import random_name, random_surname

# RNG salt — keeps the prehistory stream independent of the protagonist's
# trait roll + social-circle seeding, so changing one never shifts another.
_PREHISTORY_SALT = 0x9E3779B9

# Default reach: ~120 years back covers three generations of ancestry plus
# a couple of generations of historical figures.
DEFAULT_DEPTH_YEARS = 120

# Archetypes → deed phrasings. Each archetype gets a small pool so two
# figures of the same archetype don't read identically.
_ARCHETYPE_DEEDS: dict[str, tuple[str, ...]] = {
    "ruler": (
        "held the region together through a hard decade",
        "redrew the borders and never apologized for it",
        "ruled with a steady, joyless competence",
    ),
    "artist": (
        "painted the murals the old quarter still argues about",
        "wrote the songs everyone's grandparents hummed",
        "sculpted the figures in the central square",
    ),
    "outlaw": (
        "robbed the rail line and was never caught",
        "ran the underground that the city pretended not to need",
        "vanished with a fortune and a dozen legends",
    ),
    "builder": (
        "raised the bridge that still carries the morning traffic",
        "founded the works that employed half the valley",
        "laid the streets the city grew along",
    ),
    "healer": (
        "stayed through the plague when others fled",
        "opened the clinic that outlived them by generations",
        "trained the physicians who trained the next",
    ),
    "general": (
        "won the war that's taught in every schoolroom",
        "lost the battle that ended the old order",
        "held the pass against impossible odds",
    ),
    "inventor": (
        "built the machine that changed how the region worked",
        "patented the thing in everyone's kitchen now",
        "died poor having given the world something it kept",
    ),
    "merchant": (
        "opened the trade road the maps still follow",
        "cornered a market and a memory",
        "turned a single stall into a dynasty of shops",
    ),
}
_ARCHETYPES: tuple[str, ...] = tuple(_ARCHETYPE_DEEDS.keys())

# Historical event kinds → title pools.
_EVENT_TITLES: dict[str, tuple[str, ...]] = {
    "war": ("The Long War", "The Border Conflict", "The Winter Campaign"),
    "boom": ("The Great Boom", "The Gilded Years", "The Building Decade"),
    "plague": ("The Grey Plague", "The Fever Years", "The Quiet Sickness"),
    "cultural_movement": ("The Awakening", "The New Wave", "The Reform Years"),
    "disaster": ("The Great Flood", "The Long Drought", "The Quake"),
    "discovery": ("The Discovery", "The Breakthrough Era", "The Opening"),
}
_EVENT_KINDS: tuple[str, ...] = tuple(_EVENT_TITLES.keys())

_EVENT_DESCRIPTIONS: dict[str, str] = {
    "war": "Borders moved; a generation came home changed or not at all.",
    "boom": "Money was easy, ambition cheap, and the skyline grew teeth.",
    "plague": "Doors stayed shut; the living counted the missing.",
    "cultural_movement": "The old certainties cracked and something new poured in.",
    "disaster": "The land reminded everyone who was actually in charge.",
    "discovery": "One finding rearranged what people thought was possible.",
}


_OCCUPATIONS: tuple[str, ...] = (
    "farmer", "schoolteacher", "shopkeeper", "dockworker", "clerk",
    "nurse", "carpenter", "seamstress", "railwayman", "miner",
    "baker", "fisher", "soldier", "preacher", "midwife",
)


def _figure_count(depth_years: int) -> int:
    # ~1 figure per 15 years, clamped to a readable 4-10.
    return max(4, min(10, depth_years // 15))


def _event_count(depth_years: int) -> int:
    return max(3, min(8, depth_years // 18))


def generate_prehistory(
    seed: int,
    birth_year: int,
    depth_years: int = DEFAULT_DEPTH_YEARS,
) -> WorldHistory:
    """Deterministically build the world's backdrop before ``birth_year``.

    Pure function of (seed, birth_year, depth_years). Same inputs → same
    history, every time.
    """
    rng = random.Random((seed ^ _PREHISTORY_SALT) & 0xFFFFFFFF)
    founding_year = birth_year - depth_years

    # ---- historical figures ----
    figures: list[HistoricalFigure] = []
    n_fig = _figure_count(depth_years)
    for i in range(n_fig):
        archetype = rng.choice(_ARCHETYPES)
        deed = rng.choice(_ARCHETYPE_DEEDS[archetype])
        era_year = founding_year + rng.randint(0, max(1, depth_years - 10))
        notability = round(rng.uniform(0.3, 1.0), 3)
        figures.append(HistoricalFigure(
            id=f"hist_fig_{seed}_{i}",
            name=f"{random_name(rng)} {random_surname(rng)}",
            era_year=era_year,
            archetype=archetype,
            deed=deed,
            notability=notability,
        ))
    figures.sort(key=lambda f: f.era_year)

    # ---- historical events ----
    events: list[HistoricalEvent] = []
    n_ev = _event_count(depth_years)
    for i in range(n_ev):
        kind = rng.choice(_EVENT_KINDS)
        year = founding_year + rng.randint(0, max(1, depth_years - 1))
        events.append(HistoricalEvent(
            year=year,
            kind=kind,
            title=rng.choice(_EVENT_TITLES[kind]),
            description=_EVENT_DESCRIPTIONS[kind],
        ))
    events.sort(key=lambda e: e.year)

    # ---- ancestry (3 generations back) ----
    ancestry: list[Ancestor] = []
    lineage_notability = 0.0
    # One ancestral line MAY descend from a notable figure. Pick the most
    # notable figure as the candidate; a ~35% roll grants "old blood".
    notable_figure = max(figures, key=lambda f: f.notability) if figures else None
    old_blood = notable_figure is not None and rng.random() < 0.35

    # 4 grandparents (gen 2), 4 great-grandparents (gen 3) — eight ancestors.
    gen_specs = [(2, 4, 50), (3, 4, 75)]  # (generation, count, years_back)
    notable_assigned = False
    for generation, count, back in gen_specs:
        for j in range(count):
            traits = TraitVector(
                openness=round(rng.uniform(-1.2, 1.2), 3),
                conscientiousness=round(rng.uniform(-1.2, 1.3), 3),
                extraversion=round(rng.uniform(-1.2, 1.2), 3),
                agreeableness=round(rng.uniform(-1.2, 1.2), 3),
                neuroticism=round(rng.uniform(-1.2, 1.2), 3),
                ambition=round(rng.uniform(-1.2, 1.3), 3),
                traditionalism=round(rng.uniform(-1.0, 1.5), 3),
            )
            is_notable = False
            linked = None
            # Grant old blood to exactly one gen-2 ancestor.
            if old_blood and not notable_assigned and generation == 2 and j == 0:
                is_notable = True
                notable_assigned = True
                linked = notable_figure.id  # type: ignore[union-attr]
                lineage_notability = notable_figure.notability  # type: ignore[union-attr]
            ancestry.append(Ancestor(
                id=f"ancestor_{seed}_{generation}_{j}",
                name=f"{random_name(rng)} {random_surname(rng)}",
                generation=generation,
                traits=traits,
                occupation=rng.choice(_OCCUPATIONS),
                notable=is_notable,
                linked_figure_id=linked,
            ))

    return WorldHistory(
        founding_year=founding_year,
        depth_years=depth_years,
        figures=figures,
        events=events,
        ancestry=ancestry,
        lineage_notability=round(lineage_notability, 3),
    )


# Heritability: how strongly grandparents' mean traits pull the
# protagonist. Deliberately gentle — ancestry biases, it doesn't dictate.
_HERITABILITY_WEIGHT = 0.15


def apply_ancestral_heritability(prot_traits: TraitVector, history: WorldHistory) -> None:
    """Blend the grandparents' mean traits lightly into the protagonist's,
    in place, clamped to the [-2, 2] band. Gen-2 (grandparents) only — the
    closest ancestral signal. No-op when no grandparents exist.
    """
    grands = history.grandparents()
    if not grands:
        return
    for axis in type(prot_traits).model_fields:
        mean = sum(float(getattr(g.traits, axis)) for g in grands) / len(grands)
        current = float(getattr(prot_traits, axis))
        blended = current + _HERITABILITY_WEIGHT * (mean - current)
        setattr(prot_traits, axis, max(-2.0, min(2.0, blended)))


__all__ = [
    "generate_prehistory",
    "apply_ancestral_heritability",
    "DEFAULT_DEPTH_YEARS",
]
