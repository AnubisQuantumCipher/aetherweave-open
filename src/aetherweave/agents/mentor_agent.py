"""MentorAgent — designate one high-trust adult NPC as the protagonist's mentor.

Once per protagonist life: scan the relationship graph for the highest-trust
adult NPC and tag that outgoing edge with ``kind="mentor_tagged"`` in its
history. With a mentor present, ladder-tracked skills receive a small per-tick
acceleration bonus, and a "Coaching session" social event fires
probabilistically so the relationship visibly shapes the year.

Determinism: every draw routes through ``rng_factory("mentor")``. The mentor
selection itself is deterministic (max trust, tie-break by character id), so
the same world reproduces the same mentor.

Skip-slices key: ``mentor`` is not in the engine's owned_slices set, so this
agent runs as a pure additive slice — it cannot collide with inline biology /
career / social chunks.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# Adult floor for mentor eligibility. Matches the convention used by CareerAgent
# (_NPC_ADULT_AGE_MIN = 18) — a 12-year-old can't realistically coach the
# protagonist on the skills_ladder.
_MENTOR_ADULT_AGE_MIN: int = 18

# Outgoing protagonist edge salience floor. Mirrors the threshold used by
# BiologyAgent's salient-NPC selector so we only consider relationships the
# protagonist actually invests in.
_MENTOR_SALIENCE_FLOOR: float = 1.0

# Per-tick ladder bonus applied to every tracked skill while a mentor exists.
_SKILL_BUMP_PER_TICK: float = 0.05

# Probability of emitting a coaching-session event each mentor-active tick.
_COACHING_EVENT_PROB: float = 0.10

# History marker kind. Searched via exact match in any direction so we can't
# accidentally double-tag the same edge across ticks.
_MENTOR_KIND: str = "mentor_tagged"


class MentorAgent(AgentBase):
    """Owns the once-per-life mentor designation and its skill-growth bonus.

    On every tick:
      1. If no mentor edge exists yet, search the protagonist's outgoing
         edges for the highest-trust adult and tag it.
      2. If a mentor IS present, bump every tracked ladder skill by
         ``_SKILL_BUMP_PER_TICK`` (capped at each skill's ceiling) and roll
         the coaching-event probability.
    """

    name = "mentor"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("mentor")
        prot = world.protagonist()

        mentor_id = self._existing_mentor_id(world)
        events: list[Event] = []

        if mentor_id is None:
            mentor_id = self._select_mentor(world, year)
            if mentor_id is not None:
                self._tag_mentor(world, mentor_id, year)

        if mentor_id is None:
            return events

        mentor = world.characters.get(mentor_id)
        if mentor is None or mentor.death_year is not None:
            # Mentor died or was pruned — no skill bonus, no event, but the
            # historical tag stays so we don't re-pick a fresh mentor and
            # double the lifetime quota.
            return events

        for progress in prot.skills_ladder.values():
            progress.level = min(progress.ceiling, progress.level + _SKILL_BUMP_PER_TICK)

        if rng.random() < _COACHING_EVENT_PROB:
            events.append(Event(
                year=year,
                category="social",
                title=f"Coaching session with {mentor.name}",
                description=(
                    f"{mentor.name} sits down with {prot.name} for a focused "
                    f"coaching session — sharpening the craft, one nudge at a time."
                ),
                involved=[mentor.id],
                actor_id=mentor.id,
                tags=["mentor"],
                ripple_horizon=1, origin="agent:mentor",
            ))
        return events

    @staticmethod
    def _existing_mentor_id(world: WorldState) -> str | None:
        """Return the mentor character id if any protagonist edge has been
        tagged in the past — direction-agnostic so a future edit that tags
        the inbound edge still counts as 'already mentored'.
        """
        pid = world.protagonist_id
        for (a, b), rel in world.graph.edges.items():
            if pid not in (a, b):
                continue
            for entry in rel.history:
                if entry.get("kind") == _MENTOR_KIND:
                    return b if a == pid else a
        return None

    @staticmethod
    def _select_mentor(world: WorldState, year: int) -> str | None:
        """Pick the highest-trust salient adult NPC on a protagonist outgoing
        edge. Stable tie-break by ascending character id so determinism holds
        across runs.
        """
        pid = world.protagonist_id
        best_id: str | None = None
        best_trust: float = -1.0
        for (a, b), rel in world.graph.edges.items():
            if a != pid:
                continue
            if rel.salience <= _MENTOR_SALIENCE_FLOOR:
                continue
            other = world.characters.get(b)
            if other is None or other.is_protagonist:
                continue
            if other.death_year is not None:
                continue
            age = year - other.birth_year
            if age < _MENTOR_ADULT_AGE_MIN:
                continue
            if rel.trust > best_trust or (rel.trust == best_trust and (best_id is None or b < best_id)):
                best_trust = rel.trust
                best_id = b
        return best_id

    @staticmethod
    def _tag_mentor(world: WorldState, mentor_id: str, year: int) -> None:
        """Append the mentor-tagged history marker on the protagonist's
        outgoing edge. Goes through ``update_from_event`` so salience +
        last_interact_year refresh consistently with the rest of the graph.
        """
        pid = world.protagonist_id
        mentor = world.characters[mentor_id]
        world.graph.update_from_event(
            from_id=pid,
            to_id=mentor_id,
            year=year,
            kind=_MENTOR_KIND,
            delta_aff=0.0,
            delta_trust=0.0,
            summary=f"recognized {mentor.name} as a mentor",
        )


__all__ = ["MentorAgent"]
