"""Challenge modes — data-driven life starts.

A Challenge is a designer-authored bundle in ``data/challenges.yaml`` that
mutates a freshly created world to bias the run toward a specific shape
(rags-to-riches, born-to-privilege, plague era, etc.). The pure deterministic
engine still owns RNG and rules — challenges only adjust the *starting*
values that ``create_initial_world`` produced.

Design contract:

  - Pure. No I/O beyond the lru_cached YAML read. ``apply_challenge`` is the
    only mutator and is deterministic given the world snapshot.
  - Fail closed. An unknown ``init_overrides`` key raises ValueError at
    load time so a typo never silently does nothing.
  - Idempotent in shape. The catalog reload + apply pair always produces the
    same world for the same (seed, challenge_id) pair — required for the
    determinism harness.

Mirrors the loader pattern used by ``agents/legacy.py`` and
``simulation/events.py`` (yaml.safe_load → pydantic model → cached tuple).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.models import WorldState

_DEFAULT_CHALLENGE_PATH = (
    catalog_path("challenges.yaml")
)

# Allowed top-level override keys. Dotted keys (reputation.*, trait_bias.*,
# values_alignment.*) are validated by prefix in _apply_one_override.
_SCALAR_KEYS: frozenset[str] = frozenset({
    "wealth_proxy",
    "starting_year_offset",
    "world_econ_mood",
    "macro_seed",
})
_DOTTED_PREFIXES: frozenset[str] = frozenset({
    "reputation",
    "trait_bias",
    "values_alignment",
})

_REPUTATION_AXES: frozenset[str] = frozenset({
    "legal", "social", "professional", "fulfillment", "criminal_record",
})


class Challenge(BaseModel):
    """One YAML entry. ``init_overrides`` is intentionally typed loosely
    (dict[str, Any]) so the DSL stays expressive — validation is structural,
    performed by ``_validate_overrides`` at load time."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    title: str
    description: str
    init_overrides: dict[str, Any] = Field(default_factory=dict)
    success_hints: str = ""


def _validate_overrides(challenge_id: str, overrides: dict[str, Any]) -> None:
    """Raise ValueError on any unsupported key so typos never silently no-op.

    Dotted keys must use one of the known prefixes; their tail must be a
    known sub-field. This mirrors the fail-closed posture of trait_gates
    in the event catalog.
    """
    for key in overrides:
        if key in _SCALAR_KEYS:
            continue
        prefix, _, tail = key.partition(".")
        if not tail or prefix not in _DOTTED_PREFIXES:
            raise ValueError(
                f"challenge '{challenge_id}': unknown override key '{key}'"
            )
        if prefix == "reputation" and tail not in _REPUTATION_AXES:
            raise ValueError(
                f"challenge '{challenge_id}': unknown reputation axis '{tail}'"
            )


@lru_cache(maxsize=4)
def load_challenge_catalog(path: Path | None = None) -> tuple[Challenge, ...]:
    """Load + cache the YAML catalog. Returns a tuple (cache-hashable).

    Raises FileNotFoundError when the catalog is missing; ValueError when an
    entry is malformed, carries a duplicate id, or uses an unknown override
    key.
    """
    p = path if path is not None else _DEFAULT_CHALLENGE_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "challenges" not in raw:
        raise ValueError(f"challenge catalog at {p} missing 'challenges' top-level key")
    out: list[Challenge] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["challenges"]):
        ch = Challenge.model_validate(entry)
        if ch.id in seen:
            raise ValueError(f"duplicate challenge id '{ch.id}' at index {idx}")
        _validate_overrides(ch.id, ch.init_overrides)
        seen.add(ch.id)
        out.append(ch)
    return tuple(out)


def list_challenge_ids(path: Path | None = None) -> list[str]:
    """Stable order list of challenge ids for CLI/TUI selectors."""
    return [c.id for c in load_challenge_catalog(path)]


def get_challenge(challenge_id: str, path: Path | None = None) -> Challenge:
    """Lookup helper. Raises KeyError when the id is not in the catalog."""
    for ch in load_challenge_catalog(path):
        if ch.id == challenge_id:
            return ch
    raise KeyError(f"no such challenge id: {challenge_id!r}")


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _apply_trait_bias(world: WorldState, field: str, delta: float) -> None:
    """Add ``delta`` to ``protagonist.traits.<field>``, clamped to [-2, 2].

    Unknown trait fields raise ValueError so a typo surfaces during
    apply_challenge (in addition to the structural load check).
    """
    prot = world.protagonist()
    traits = prot.traits
    if field not in type(traits).model_fields:
        raise ValueError(f"unknown trait field '{field}'")
    current = float(getattr(traits, field))
    setattr(traits, field, _clamp(current + float(delta), -2.0, 2.0))
    prot.traits = traits


def _apply_reputation(world: WorldState, axis: str, value: float) -> None:
    prot = world.protagonist()
    rep = prot.reputation
    setattr(rep, axis, _clamp(float(value), -1.0, 1.0))
    prot.reputation = rep


def _apply_macro_seed(world: WorldState, records: list[dict[str, Any]]) -> None:
    """Pre-seed ``world.macro_events`` with offset-relative records.

    Each record has a ``year_offset`` relative to ``world.current_year``
    (negative = past, so e.g. a recent pandemic at offset -2 means it
    fired 2 years before the protagonist's start year). The cooldown
    logic in WorldAgent honors absolute years so this slot-fits cleanly
    into the existing tick.
    """
    base_year = world.current_year
    seeded: list[dict[str, Any]] = []
    for rec in records:
        if not isinstance(rec, dict):
            raise ValueError(f"macro_seed entry must be a dict, got {type(rec).__name__}")
        kind = rec.get("kind")
        if not isinstance(kind, str):
            raise ValueError("macro_seed entry missing string 'kind'")
        offset = int(rec.get("year_offset", 0))
        seeded.append({
            "year": base_year + offset,
            "kind": kind,
            "duration_hint": int(rec.get("duration_hint", 3)),
            "mood_shift": float(rec.get("mood_shift", 0.0)),
        })
    # Append rather than overwrite — keeps the door open for future
    # challenges that layer onto an already-populated world (e.g. a
    # continue_as_child world being re-skinned).
    world.macro_events = list(world.macro_events) + seeded


def _apply_one_override(world: WorldState, key: str, value: Any) -> None:
    """Dispatch a single override entry. Pure mutation on the supplied
    world. Unknown keys raise (load-time validation is a backstop; this
    keeps apply usable on hand-built dicts too)."""
    if key == "wealth_proxy":
        prot = world.protagonist()
        prot.values_alignment["wealth_proxy"] = _clamp(float(value), 0.0, 1.0)
        return
    if key == "world_econ_mood":
        world.world_econ_mood = _clamp(float(value), -0.9, 0.9)
        return
    if key == "starting_year_offset":
        offset = int(value)
        world.current_year = world.current_year + offset
        return
    if key == "macro_seed":
        if not isinstance(value, list):
            raise ValueError("macro_seed override must be a list")
        _apply_macro_seed(world, value)
        return

    prefix, _, tail = key.partition(".")
    if prefix == "reputation":
        if tail not in _REPUTATION_AXES:
            raise ValueError(f"unknown reputation axis '{tail}'")
        _apply_reputation(world, tail, float(value))
        return
    if prefix == "trait_bias":
        _apply_trait_bias(world, tail, float(value))
        return
    if prefix == "values_alignment":
        prot = world.protagonist()
        prot.values_alignment[tail] = _clamp(float(value), 0.0, 1.0)
        return

    raise ValueError(f"unknown override key '{key}'")


def apply_challenge(world: WorldState, challenge: Challenge) -> WorldState:
    """Mutate ``world`` in place per ``challenge.init_overrides``. Returns
    the same world for call-chain convenience.

    Determinism: ordering follows YAML key order (Python dict preserves
    insertion since 3.7) so a designer authoring an override sees the
    same apply sequence at runtime.
    """
    for key, value in challenge.init_overrides.items():
        _apply_one_override(world, key, value)
    from aetherweave import authority
    if world._local_save_token is None:
        authority.seal(world)
    return world


__all__ = [
    "Challenge",
    "apply_challenge",
    "get_challenge",
    "list_challenge_ids",
    "load_challenge_catalog",
]
