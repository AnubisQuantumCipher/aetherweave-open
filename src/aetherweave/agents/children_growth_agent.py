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

Idempotency: milestones are persisted on each parent and checked against the recorded child/year.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.models.family import FamilyTree

# The four ages the agent fires on. Frozen so adding a new milestone is a
# deliberate constant change rather than a runtime tweak.
_MILESTONE_AGES: frozenset[int] = frozenset({5, 13, 18, 25})


class ChildrenGrowthAgent(AgentBase):
    """Emit a family Event once per child's milestone, per protagonist."""

    name = "children_growth"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng_factory("children_growth")  # reserve the deterministic stream
        prot_id = world.protagonist_id
        tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)

        events: list[Event] = []
        for child_id in tree.children_of(prot_id):
            child = world.characters.get(child_id)
            if child is None or (world.schema_version >= 2 and child.death_year is not None
                                 and child.death_year <= year):
                continue
            age = world.current_year - child.birth_year
            if age not in _MILESTONE_AGES:
                continue
            prot = world.protagonist()
            seen = prot.child_milestones_seen.setdefault(child_id, [])
            if age in seen:
                continue
            seen.append(age)
            if any(ev.year == year and ev.origin == "agent:children_growth"
                   and child_id in ev.involved for ev in world.event_log):
                continue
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
