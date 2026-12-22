"""Agent protocol + base class for Director-driven life simulation.

Phase 2 introduces a swarm of specialized agents (Biology, Career, Social,
Curator, etc.) that each own a slice of the per-year tick. The Director
orchestrates them; agents are pure-rules-first and may optionally use the
LLM for flavor only.

Determinism contract: an agent MUST derive every random draw from the
`rng_factory(category)` callable. The Director constructs the factory so
that (seed, year, category) collisions are impossible across agents.
"""
from __future__ import annotations

import random
from typing import Callable, Protocol, runtime_checkable

from aetherweave.models import ActionIntent, Event, WorldState

RngFactory = Callable[[str], random.Random]


@runtime_checkable
class LifeAgent(Protocol):
    """Structural type every Director-registered agent must satisfy.

    Methods beyond `tick` are optional in spirit — concrete agents may
    return None / [] when they have nothing to contribute. AgentBase
    below provides safe no-op defaults so subclasses only override what
    they actually own.
    """

    name: str

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        ...

    def propose_action(self, world: WorldState, year: int) -> ActionIntent | None:
        ...

    def narrate(self, year: int, events: list[Event]) -> str | None:
        ...


class AgentBase:
    """Concrete no-op base. Subclasses override the methods they own.

    Not abstract on purpose: a minimal NoopAgent (used in tests + as the
    Director's fallback) can be instantiated directly with just a name.
    """

    name: str = "agent"

    def __init__(self, name: str | None = None) -> None:
        if name is not None:
            self.name = name

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        return []

    def propose_action(self, world: WorldState, year: int) -> ActionIntent | None:
        return None

    def narrate(self, year: int, events: list[Event]) -> str | None:
        return None


__all__ = ["LifeAgent", "AgentBase", "RngFactory"]
