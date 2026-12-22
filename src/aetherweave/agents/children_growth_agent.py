"""ChildrenGrowthAgent — milestone events when a protagonist child hits 5/13/18/25.

The four ages correspond to the cultural beats kindergarten / teen-onset /
adulthood / quarter-life — each one a moment a parent actually feels. The
agent reads the family graph fresh every tick (so adoptions or late births
discovered after this agent was constructed still get tracked) and emits
one Event per (child, milestone) pair, never twice for the same pair.

Determinism: no random draws — milestone math is pure on ages. The
rng_factory handle is reserved under a unique ``children_growth`` category
so a future jitter (e.g. flavor variants) can plug in without breaking the
seed contract.

Idempotency: the (child_id, age) latch lives on the instance, not on
``WorldState``. A reload of a saved world starts the latch empty; we
prefer that to silently smuggling agent-internal state through the save
format. If a child already passed a milestone before a reload, no event
re-fires until the NEXT milestone age — the latch records every age it
*sees fire*, and a child is observed at exactly one age per tick.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.models.family import FamilyTree

# The four ages the agent fires on. Frozen so adding a new milestone is a
# deliberate constant change rather than a runtime tweak.
_MILESTONE_AGES: frozenset[int] = frozenset({5, 13, 18, 25})


class ChildrenGrowthAgent(AgentBase):
    """Emit a family Event when a protagonist's direct child hits 5/13/18/25.

    Holds a ``_fired`` set of ``(child_id, age)`` pairs so the same
    milestone never emits twice across the Director's lifetime. Direct
    children only — grand-children flow through ``descendants_of`` and
    are intentionally out of scope here.
    """

    name = "children_growth"

    def __init__(self, name: str | None = None) -> None:
        super().__init__(name)
        self._fired: set[tuple[str, int]] = set()

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng_factory("children_growth")  # reserve the deterministic stream
        prot_id = world.protagonist_id
        tree = FamilyTree.from_graph(world.graph, character_ids=world.characters.keys())

        events: list[Event] = []
        for child_id in tree.children_of(prot_id):
            child = world.characters.get(child_id)
            if child is None:
                continue
            age = world.current_year - child.birth_year
            if age not in _MILESTONE_AGES:
                continue
            key = (child_id, age)
            if key in self._fired:
                continue
            self._fired.add(key)
            events.append(Event(
                year=year,
                category="family",
                title=f"{child.name} turned {age}",
                description=(
                    f"At year {year}, {child.name} reaches age {age} — a milestone "
                    f"in {world.characters[prot_id].name}'s life as a parent."
                ),
                tags=["milestone", "child"],
                involved=[child_id],
                ripple_horizon=1,
                impacts={"mental_stability": 2.0}, origin="agent:children_growth",
            ))
        return events


__all__ = ["ChildrenGrowthAgent"]
