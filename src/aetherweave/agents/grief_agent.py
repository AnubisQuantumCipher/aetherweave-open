"""GriefAgent — emits family-grief events when bonded NPCs die.

When an NPC the protagonist had a salient relationship with dies on the
PREVIOUS tick (``death_year == current_year - 1``), this agent emits a
``family`` event titled ``Lost {name}`` with a five-year ripple horizon
and stress + mental_stability impacts that flow through
``apply_event_impacts`` like any other curator/agent event.

Why "previous tick" and not "this tick": death is committed by other
agents (biology / family / mortality) during their own tick, which may
run before OR after grief depending on registration order. Reading
``death_year == current_year - 1`` makes the grief reaction independent
of intra-tick agent ordering — by the time we look, the death is
already a closed fact on the world.

Bonded threshold: an NPC counts as bonded if EITHER edge direction
between the protagonist and that NPC carries ``salience > 2.0`` OR
``affection > 50``. Either-direction is intentional — a parent who
loved the protagonist deeply but whose feelings weren't reciprocated
still triggers grief when they die.

Per-tick cap: at most 3 grief events fire in a single year so a
plague / war / family-wipeout doesn't drown the event log in one tick.
Ranking is by max edge salience desc, then character id asc — stable
and replay-safe.

Determinism: a category-isolated ``rng_factory("grief")`` is pulled at
the start of tick. The current rule path uses no randomness, but the
rng is reserved so future flavor draws (description variations, coping
tags) stay deterministic without a contract change.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Character, Event, WorldState

# Bonded thresholds — either condition on either edge direction qualifies.
_SALIENCE_FLOOR: float = 2.0
_AFFECTION_FLOOR: float = 50.0

# How many grief events may fire in a single tick.
_MAX_GRIEF_PER_TICK: int = 3

# Ripple horizon and impact magnitudes for a single loss.
_GRIEF_RIPPLE_HORIZON: int = 5
_GRIEF_STRESS_DELTA: float = 0.20
_GRIEF_MENTAL_DELTA: float = -8.0


class GriefAgent(AgentBase):
    """Owns the grief-on-bonded-death reaction."""

    name = "grief"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        _ = rng_factory("grief")  # reserved — keeps determinism contract honest
        prot = world.protagonist()
        target_death_year = year - 1

        losses: list[tuple[float, Character]] = []
        for npc in world.characters.values():
            if npc.id == prot.id:
                continue
            if npc.death_year != target_death_year:
                continue
            bond = _max_bond(world, prot.id, npc.id)
            if bond is None:
                continue
            losses.append((bond, npc))

        # Stable rank: strongest bond first, character id as tiebreaker.
        losses.sort(key=lambda item: (-item[0], item[1].id))

        events: list[Event] = []
        for _bond, npc in losses[:_MAX_GRIEF_PER_TICK]:
            events.append(Event(
                year=year,
                category="family",
                title=f"Lost {npc.name}",
                description=(
                    f"{prot.name} carries the absence of {npc.name}, "
                    f"who died last year."
                ),
                impacts={
                    "stress_load": _GRIEF_STRESS_DELTA,
                    "mental_stability": _GRIEF_MENTAL_DELTA,
                },
                involved=[npc.id],
                tags=["loss", "grief"],
                ripple_horizon=_GRIEF_RIPPLE_HORIZON, origin="agent:grief",
            ))
        return events


def _max_bond(world: WorldState, prot_id: str, npc_id: str) -> float | None:
    """Return the max salience across both edge directions IF bonded.

    Bonded means either edge has ``salience > _SALIENCE_FLOOR`` OR
    ``affection > _AFFECTION_FLOOR``. Returns the larger salience seen
    (used purely as a stable ranking key) or None if neither edge
    qualifies.
    """
    best: float | None = None
    for src, dst in ((prot_id, npc_id), (npc_id, prot_id)):
        rel = world.graph.get(src, dst)
        if rel is None:
            continue
        if rel.salience > _SALIENCE_FLOOR or rel.affection > _AFFECTION_FLOOR:
            if best is None or rel.salience > best:
                best = rel.salience
    return best


__all__ = ["GriefAgent"]
