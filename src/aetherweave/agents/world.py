"""WorldAgent — macro-environment slice of the per-year tick.

Owns two concerns that previously lived inline in ``core_rules_tick``:

  1. The yearly random walk of ``world.world_econ_mood`` in [-0.9, 0.9].
     Bounded so a long bad streak can't break event-affinity math.
  2. Occasional macro events every ~7-20 years (recession, boom, war,
     pandemic, tech_wave) that emit a ``category='world'`` Event with a
     non-trivial ``ripple_horizon`` so ConsequenceAgent can carry the
     downstream pressure for several ticks via the standard ripple path.

Generational shifts are persisted on ``world.macro_events`` as a small
history dict (kind, year, duration_hint, mood_shift) so future agents
(and the UI / postmortem) can read the full historical arc without
walking the entire event log.

The agent is registered with ``name='world'`` and engine.core_rules_tick
detects the registration to skip the inline econ-walk block — keeping
the existing single-source-of-truth shape every other agent uses.

Determinism: every draw goes through ``rng_factory("world")``.
"""
from __future__ import annotations

import random
from typing import Any

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# Random-walk step half-width. Matches the engine's prior coefficient
# so a freshly-extracted WorldAgent reproduces the inline behavior.
_ECON_STEP_HALF = 0.09  # rng.random() - 0.5 has half-width 0.5; *0.18 → 0.09 max step
_ECON_BOUND = 0.9

# Per-year base probability that a macro event fires. With this floor a
# century usually sees 4-8 macro events; combined with the cooldown
# below the median spacing lands in the 7-20 year band the spec asks
# for.
_BASE_MACRO_PROB = 0.10
_MIN_GAP_YEARS = 5  # never fire two macro events back-to-back

# Each macro kind carries (mood_shift, duration_hint, ripple_horizon,
# description, tags). Mood shift is APPLIED on top of the walk — a
# recession drags world_econ_mood down; a boom lifts it.
_MACRO_CATALOG: dict[str, dict[str, Any]] = {
    "recession": {
        "mood_shift": -0.35,
        "duration_hint": 3,
        "ripple_horizon": 5,
        "description": "Markets contract; layoffs ripple through every sector.",
        "tags": ["world", "macro", "recession", "downturn"],
    },
    "boom": {
        "mood_shift": 0.30,
        "duration_hint": 4,
        "ripple_horizon": 4,
        "description": "A broad expansion lifts wages, hiring, and confidence.",
        "tags": ["world", "macro", "boom", "expansion"],
    },
    "war": {
        "mood_shift": -0.45,
        "duration_hint": 4,
        "ripple_horizon": 6,
        "description": "Distant conflict reshapes supply chains and headlines.",
        "tags": ["world", "macro", "war", "conflict"],
    },
    "pandemic": {
        "mood_shift": -0.40,
        "duration_hint": 3,
        "ripple_horizon": 5,
        "description": "A widespread illness reorders work, travel, and trust.",
        "tags": ["world", "macro", "pandemic", "health"],
    },
    "tech_wave": {
        "mood_shift": 0.20,
        "duration_hint": 5,
        "ripple_horizon": 4,
        "description": "A new technology wave reshuffles winners and losers.",
        "tags": ["world", "macro", "tech_wave"],
    },
}

# Weighted draw — booms slightly less rare than wars/pandemics so the
# distribution doesn't feel relentlessly grim across a 70-year life.
_MACRO_WEIGHTS: dict[str, float] = {
    "recession": 1.4,
    "boom": 1.2,
    "war": 0.8,
    "pandemic": 0.7,
    "tech_wave": 1.0,
}


class WorldAgent(AgentBase):
    """Owns world_econ_mood + macro events.

    Reads the macro history from ``world.macro_events`` so its cooldown
    survives save/load round-trips — no instance state.
    """

    name = "world"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("world")

        # 1. Random walk of econ mood, bounded.
        step = (rng.random() - 0.5) * 2.0 * _ECON_STEP_HALF
        world.world_econ_mood = max(-_ECON_BOUND, min(_ECON_BOUND, world.world_econ_mood + step))

        # 2. Maybe fire a macro event — gated by cooldown so they actually
        #    spread across the life, not bunch up after a high-probability
        #    streak.
        if not self._cooldown_clear(world, year):
            return []

        if rng.random() >= _BASE_MACRO_PROB:
            return []

        kind = self._pick_kind(rng)
        spec = _MACRO_CATALOG[kind]

        # Apply the macro's mood shift immediately so this tick's
        # downstream agents (career promotion gates, event affinity) see
        # the new baseline. Bound through the same clamp as the walk.
        shift = float(spec["mood_shift"])
        world.world_econ_mood = max(-_ECON_BOUND, min(_ECON_BOUND, world.world_econ_mood + shift))

        # Persist the generational shift onto the world history.
        record: dict[str, Any] = {
            "year": year,
            "kind": kind,
            "duration_hint": int(spec["duration_hint"]),
            "mood_shift": shift,
        }
        world.macro_events.append(record)

        return [Event(
            year=year,
            category="world",
            title=f"Macro shift: {kind}",
            description=str(spec["description"]),
            impacts={},  # ConsequenceAgent uses the ripple_horizon path; no per-tick stat hit
            tags=list(spec["tags"]),
            ripple_horizon=int(spec["ripple_horizon"]),
            origin="agent:world",
        )]

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _cooldown_clear(world: WorldState, year: int) -> bool:
        """True when the last recorded macro event is at least
        ``_MIN_GAP_YEARS`` ago. Empty history is always clear.
        """
        if not world.macro_events:
            return True
        last = max(int(rec.get("year", 0)) for rec in world.macro_events)
        return (year - last) >= _MIN_GAP_YEARS

    @staticmethod
    def _pick_kind(rng: random.Random) -> str:
        kinds = list(_MACRO_CATALOG.keys())
        weights = [_MACRO_WEIGHTS[k] for k in kinds]
        return rng.choices(kinds, weights=weights, k=1)[0]


__all__ = ["WorldAgent"]
