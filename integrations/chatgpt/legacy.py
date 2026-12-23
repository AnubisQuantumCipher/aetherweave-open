"""A one-time, simulated decision about a recorded inheritance."""

from dataclasses import dataclass
from math import floor

from aetherweave.models import Event, Relationship, WorldState
from aetherweave.simulation.engine import continue_as_child, living_children_of_protagonist


def eligible_heirs(world: WorldState):
    """A reciprocal kinship edge cannot make an older relative a descendant."""
    parent = world.protagonist()
    return [child for child in living_children_of_protagonist(world)
            if child.birth_year > parent.birth_year]


@dataclass(frozen=True, slots=True)
class Legacy:
    parent_id: str
    parent_name: str
    death_year: int
    heir_id: str
    inherited_cents: int
    sibling_id: str | None
    sibling_name: str | None
    share_cents: int
    memory: dict | None

    def card(self) -> dict:
        choices = [{"id": "keep", "label": "Keep the inheritance" if self.inherited_cents else "Begin my own chapter"}]
        if self.share_cents and self.sibling_name:
            choices.append({"id": "share", "label":
                            f"Give {self.sibling_name} ${self.share_cents / 100:,.2f}"})
        return {
            "parent_name": self.parent_name,
            "death_year": self.death_year,
            "inherited_cents": self.inherited_cents,
            "memory": self.memory,
            "choices": choices,
        }


def open_legacy(staged: WorldState, heir_id: str) -> Legacy:
    """Promote the heir on a staged world; derive displayed facts from that handoff."""
    parent = staged.protagonist()
    if parent.death_year is None:
        raise ValueError("The parent is still alive.")
    heirs = eligible_heirs(staged)
    if heir_id not in {child.id for child in heirs}:
        raise ValueError("That heir is not eligible for this life.")
    heir = staged.characters[heir_id]
    before = heir.finances.cents("liquid_savings")
    sibling = next((child for child in heirs if child.id != heir_id), None)
    # Search only recent, attributed history; an empty result is honest.
    offset = max(0, len(staged.event_log) - 256)
    memory = None
    for index in range(len(staged.event_log) - 1, offset - 1, -1):
        event = staged.event_log[index]
        if event.year >= parent.death_year or parent.id not in event.involved:
            continue
        if event.category not in {"family", "social", "career"} or "third_party" in event.tags:
            continue
        memory = {"event_index": index, "year": event.year,
                  "title": event.title, "origin": event.origin}
        break
    continue_as_child(staged, heir_id)
    heir = staged.protagonist()  # root replacement invalidates prior references
    actual = max(0, staged.protagonist().finances.cents("liquid_savings") - before)
    share_cents = min(100_000, actual // 10,
                      heir.finances.cents("liquid_savings")) if sibling else 0
    return Legacy(parent.id, parent.name, parent.death_year, heir_id, actual,
                  sibling.id if sibling else None, sibling.name if sibling else None,
                  share_cents, memory)


def resolve_legacy(staged: WorldState, legacy: Legacy, choice_id: str) -> str:
    """Apply a fictional transfer and its relationship change, without advancing time."""
    heir = staged.protagonist()
    if heir.id != legacy.heir_id or heir.death_year is not None:
        raise ValueError("This legacy belongs to a different life.")
    if choice_id == "keep":
        story = ("You kept the inheritance." if legacy.inherited_cents
                 else "You began your own chapter.")
        involved = [heir.id, legacy.parent_id]
    elif choice_id == "share" and legacy.share_cents > 0 and legacy.sibling_id is not None:
        sibling = staged.characters.get(legacy.sibling_id)
        amount = legacy.share_cents / 100
        if sibling is None or sibling.death_year is not None or heir.finances.liquid_savings < amount:
            raise ValueError("That transfer is no longer available.")
        heir.finances.transfer_to(sibling.finances, legacy.share_cents, donor_id=heir.id, recipient_id=sibling.id)
        relationship = staged.graph.get(sibling.id, heir.id)
        if relationship is None:
            relationship = Relationship(from_id=sibling.id, to_id=heir.id)
        before = relationship.trust
        relationship.trust = min(100.0, before + 5.0)
        delta = relationship.trust - before
        relationship.last_interact_year = staged.current_year
        relationship.history.append(
            {"year": staged.current_year, "kind": "legacy_share", "delta_aff": 0.0,
             "delta_trust": delta, "summary": "Shared part of the family inheritance."}
        )
        staged.graph.upsert(relationship)
        story = f"You gave {sibling.name} ${amount:,.2f} from the inheritance."
        if delta:
            story += f" Their trust in you rose by {delta:g} points."
        involved = [heir.id, sibling.id, legacy.parent_id]
    else:
        raise ValueError("That legacy choice is not available.")
    staged.event_log.append(Event(
        year=staged.current_year, category="family", title="Legacy decision recorded",
        description=story, involved=involved, tags=["family", "inheritance"],
        ripple_horizon=1, origin="rule:legacy_playtest",
    ))
    return story
