"""Category-isolated seeded RNG streams for reproducible core simulation.

Each category (health, career, social, events, family, world, chaos) gets its own
independent Random instance derived from the life seed + year + salt.

LLM-driven narrative/unique events are allowed to be non-deterministic; core stat
and record changes must remain reproducible given the same seed + ActionIntent sequence.
"""
from __future__ import annotations

import random
import zlib
from typing import Literal

RNGCategory = Literal[
    "health", "career", "social", "family", "world", "chaos", "events", "psych", "consequence", "memory", "npc", "leverage"
]


def stable_hash16(value: str) -> int:
    """Deterministic 16-bit hash of a string, stable across processes and Python versions.

    zlib.crc32 is deterministic everywhere, unlike builtin ``hash()`` which is
    randomized per process by ``PYTHONHASHSEED`` and therefore unusable for
    seed derivation that must reproduce across runs.
    """
    return zlib.crc32(value.encode("utf-8")) & 0xFFFF


# Backwards-compatible private alias. Internal callers can stay on the
# underscored name; new call-sites (e.g. ``scripts.sim_harness``) should use
# the public ``stable_hash16`` symbol.
_stable_hash16 = stable_hash16


def stable_hash32(value: str) -> int:
    """Deterministic 32-bit hash of a string. Same guarantees as ``stable_hash16``.

    Used where 16 bits of strategy-name entropy would risk seed collisions
    across a large strategy registry; 32 bits gives ~4B distinct buckets.
    """
    return zlib.crc32(value.encode("utf-8")) & 0xFFFFFFFF


def make_rng(base_seed: int, year: int, category: RNGCategory, extra_salt: str | int = 0) -> random.Random:
    """Return a fresh Random instance for the given (year, category) slice."""
    if isinstance(extra_salt, str):
        salt = stable_hash16(extra_salt)
    else:
        salt = int(extra_salt) & 0xFFFF

    # year << 16 gives ~65k years before wrap; category and salt provide the rest.
    seed = (base_seed & 0xFFFFFFFF) ^ ((year & 0xFFFF) << 16) ^ stable_hash16(category) ^ salt
    return random.Random(seed)


def seeded_choice(rng: random.Random, seq: list, default=None):
    if not seq:
        return default
    return rng.choice(seq)


def seeded_uniform(rng: random.Random, lo: float, hi: float) -> float:
    return rng.uniform(lo, hi)