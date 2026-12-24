"""Annual agent compatibility for a player-negotiated relationship journey.

No field is added to historical worlds by these readers. Legacy automation
remains unchanged unless this protagonist has opened an explicit journey.
The journey's authority owns relationship status; generic annual agents may
still model work, friendship, health, mortality, and other people's lives.
"""
from __future__ import annotations

from aetherweave.models import Character, WorldState

_ACTIVE = frozenset({"dating", "committed"})
# These catalog templates assert an unmodelled courtship/marriage/loss.
# In a negotiated life, actual transitions come from domain events instead.
_UNGROUNDED_TEMPLATES = frozenset({
    "teen_first_heartbreak", "ya_serious_relationship", "mid_marriage",
    "mid_divorce", "late_lost_partner", "late_grandchild",
})


def _current_journey(world: WorldState):
    journey = getattr(world, "relationship_journey", None)
    if (world.schema_version != 2 or journey is None
            or journey.protagonist_id != world.protagonist_id):
        return None
    return journey


def active_journey(world: WorldState) -> bool:
    journey = _current_journey(world)
    return journey is not None and journey.status in _ACTIVE


def journey_pair(world: WorldState, person_a: str, person_b: str) -> bool:
    """A previously negotiated pair must never use the legacy dating path."""
    journey = _current_journey(world)
    return any(j is not None and {person_a,person_b}=={j.protagonist_id,j.participant_id}
               for j in [*world.closed_journeys,journey])


def protected_participant(world: WorldState, person_id: str) -> bool:
    journey = _current_journey(world)
    return (journey is not None and journey.status in _ACTIVE
            and person_id == journey.participant_id)


def allows_catalog_template(world: WorldState, template_id: str) -> bool:
    return _current_journey(world) is None or template_id not in _UNGROUNDED_TEMPLATES


def include_journey_participant(
    world: WorldState, selected: list[Character], max_n: int,
) -> list[Character]:
    """Include an active adult participant without growing the NPC tick cap.

    If a shared goal is also active, preserve its existing tracked slot;
    two distinct participants can coexist within the normal bounded cohort.
    """
    journey = _current_journey(world)
    if max_n <= 0 or journey is None or journey.status not in _ACTIVE:
        return selected
    char = world.characters.get(journey.participant_id)
    if (char is None or char.is_protagonist or char.death_year is not None
            or world.current_year - char.birth_year < 18
            or any(existing.id == char.id for existing in selected)):
        return selected
    if len(selected) < max_n:
        return [*selected, char]
    goal = world.shared_ambition
    goal_id = None
    if (goal is not None and goal.status == "active"
            and goal.current_terms.protagonist_id == world.protagonist_id):
        goal_id = goal.current_terms.participant_id
    # Deterministically replace the last ordinary entry, not the goal slot.
    for idx in range(len(selected) - 1, -1, -1):
        if selected[idx].id != goal_id:
            result = list(selected)
            result[idx] = char
            return result
    return selected
