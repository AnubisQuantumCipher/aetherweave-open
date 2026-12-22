"""Embedded name pools for procedural NPC generation.

Mixed-cultural pools (Anglo, Latin, East Asian, South Asian, Slavic, African,
Middle Eastern). Deterministic via caller-supplied RNG — no module-level state,
no I/O. Lists are intentionally inline (no data file) so the package is fully
self-contained at install time.
"""
from __future__ import annotations

import random
from typing import Literal

GenderHint = Literal["m", "f", "any"] | None

_MALE_GIVEN: list[str] = [
    "Alex", "Marcus", "Theo", "Jin", "Hiro", "Diego", "Mateo", "Omar",
    "Idris", "Kofi", "Tariq", "Yusuf", "Dmitri", "Sasha", "Lukas", "Mikael",
    "Arjun", "Rohan", "Ravi", "Kenji", "Wei", "Chen", "Haruki", "Sora",
    "Lars", "Magnus", "Soren", "Andrei", "Ezra", "Noam", "Ilan", "Samir",
    "Bilal", "Ahmad", "Tomas", "Pablo", "Rafa", "Cy", "Eli", "Otis",
]

_FEMALE_GIVEN: list[str] = [
    "Maya", "Lin", "Yui", "Ines", "Ana", "Sofia", "Aisha", "Zara",
    "Amara", "Nia", "Yara", "Sana", "Rana", "Anya", "Mira", "Tatiana",
    "Priya", "Anika", "Meera", "Hana", "Mei", "Saki", "Nori", "Aiko",
    "Freya", "Liv", "Elin", "Sigrid", "Noa", "Talia", "Dalia", "Layla",
    "Imani", "Adaeze", "Sade", "Lucia", "Camila", "Sol", "Iris", "Wren",
]

_SURNAMES: list[str] = [
    "Rivera", "Chen", "Khan", "Okafor", "Nakamura", "Park", "Singh",
    "Hassan", "Ivanov", "Petrov", "Lindqvist", "Hansen", "Bauer", "Romano",
    "Costa", "Silva", "Fernandez", "Garcia", "Lopez", "Sato", "Yamamoto",
    "Tanaka", "Watanabe", "Kim", "Choi", "Nguyen", "Tran", "Patel", "Reddy",
    "Iyer", "Abara", "Bello", "Adeyemi", "Mwangi", "Mensah", "Rahimi",
    "Karimov", "Bukharin", "Sokolov", "Andersen", "Eriksson", "Holm",
    "Nilsson", "Moreno", "Vega", "Castro", "Acosta", "Suzuki", "Inoue",
    "Mori",
]


def random_name(rng: random.Random, gender_hint: GenderHint = None) -> str:
    """Pick a given name. gender_hint='m'|'f' draws from that pool; None/any mixes."""
    if gender_hint == "m":
        pool = _MALE_GIVEN
    elif gender_hint == "f":
        pool = _FEMALE_GIVEN
    else:
        # Single combined draw so the RNG cost is identical regardless of hint
        # and the output distribution stays uniform across the union.
        pool = _MALE_GIVEN + _FEMALE_GIVEN
    return rng.choice(pool)


def random_surname(rng: random.Random) -> str:
    return rng.choice(_SURNAMES)


__all__ = ["random_name", "random_surname", "GenderHint"]
