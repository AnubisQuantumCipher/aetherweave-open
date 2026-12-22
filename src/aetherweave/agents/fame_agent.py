"""FameAgent — protagonist fame_score economy with decay + event-driven bumps.

Fame is sticky but bleeds: every tick the prior year's score decays 5% so a
person who quietly retires fades from public consciousness. Achievements,
promotions, and creative wins nudge it up; scandals shoot it up the hardest
because notoriety travels faster than acclaim.

When fame crosses the 0.7 threshold for the first time, the agent emits a
single ``social`` Event titled "Famous" with a longer-than-default ripple
horizon so downstream agents (career, social) can react over the next few
years.

Determinism: ``rng_factory("fame")`` is pulled at the top of every tick.
The current rules path is fully deterministic — the rng handle is reserved
for future jitter (e.g. small per-event scandal-magnitude variance) without
breaking the contract.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# Multiplicative decay applied at the start of every tick. 5% per year so
# fame from a 0.9 peak takes ~14 years to drift below the 0.5 mid-band.
_DECAY: float = 0.95

# Per-tag bumps. Scandal wins on magnitude because tabloid attention
# outscales applause; promotions are the most modest bump because they're
# common and rarely cross into public consciousness on their own.
_TAG_BUMPS: tuple[tuple[str, float], ...] = (
    ("scandal", 0.10),
    ("creative", 0.06),
    ("achievement", 0.04),
    ("promo", 0.02),
)

# One-shot threshold + the event the agent fires when it's first breached.
_FAMOUS_THRESHOLD: float = 0.7


class FameAgent(AgentBase):
    """Owns ``protagonist.fame_score``: decay + event-driven bumps + crossing event.

    Holds a single instance-level latch ``_famous_fired`` so the "Famous"
    event only ever emits once per Director lifetime even if fame oscillates
    across the threshold. Save/load resets the latch — a fresh load with
    a protagonist already above 0.7 will NOT re-fire the event because the
    starting fame_score is treated as the baseline, not a crossing.
    """

    name = "fame"

    def __init__(self, name: str | None = None) -> None:
        super().__init__(name)
        self._famous_fired: bool = False

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng_factory("fame")  # reserve the deterministic stream even if unused this tick
        prot = world.protagonist()

        # If the protagonist starts the run already famous, treat that as
        # the baseline and suppress a one-shot fire on year 1.
        if prot.fame_score >= _FAMOUS_THRESHOLD:
            self._famous_fired = True

        prior = prot.fame_score
        decayed = prior * _DECAY

        bump = 0.0
        for ev in world.event_log:
            if ev.year != year:
                continue
            tags = set(ev.tags)
            for tag, delta in _TAG_BUMPS:
                if tag in tags:
                    bump += delta
                    break  # one bump per event, prefer the higher-priority tag

        new_score = max(0.0, min(1.0, decayed + bump))
        prot.fame_score = new_score

        events: list[Event] = []
        if not self._famous_fired and new_score >= _FAMOUS_THRESHOLD:
            self._famous_fired = True
            events.append(Event(
                year=year,
                category="social",
                title="Famous",
                description=(
                    f"At year {year}, {prot.name} crosses into public consciousness — "
                    f"fame_score {new_score:.2f}."
                ),
                tags=["fame"],
                ripple_horizon=6,
            ))
        return events


__all__ = ["FameAgent"]
