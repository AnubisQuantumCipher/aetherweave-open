"""DatingAgent — pre-marriage romance tagging on adult NPC edges.

A light layer between SocialAgent's procedural ties and FamilyAgent's
partner / marriage system. Each tick in the active age window the
protagonist may begin "dating" a random adult NPC whose edge has no
prior dating or marriage marker; previously tagged dating edges either
fade (mark as dissolved) or escalate to a deeper romance (affection +
romance bump). Marriage stays the territory of FamilyAgent — this
agent never touches edges already carrying a ``marriage`` kind.

Why history-kind tagging rather than a Relationship.tags field:
Relationship has no tags column, but every existing romantic /
mentor / family signal in the codebase rides on ``history[].kind``
markers (``romantic_start`` / ``romantic_end`` / ``mentor_tagged`` /
``marriage``). DatingAgent follows the same convention so the
graph remains the single source of truth and existing scanners
(FamilyAgent, narrative weaver) keep working.

Determinism: every random draw routes through
``rng_factory("dating")`` so a replay at the same seed reproduces
every dating transition.
"""
from __future__ import annotations

import random

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, Relationship, WorldState
from aetherweave.models.family import FamilyTree, excludes_romance

# Active age window for the protagonist. Pre-16 the dating layer stays
# quiet; past 50 long-form partnerships dominate and the light romance
# system goes silent.
_AGE_MIN: int = 16
_AGE_MAX: int = 50

# Adult NPC floor for eligibility. Mirrors the convention used by
# CareerAgent / MentorAgent so a teenager (or younger) can't become a
# dating partner on a protagonist's edge.
_NPC_ADULT_AGE_MIN: int = 18

# Base per-tick formation probability before trait scaling, plus the
# trait coefficients and the hard cap. Openness and extraversion are
# clamped to their positive halves so a deeply introverted /
# closed-off protagonist still gets the baseline chance but doesn't
# go negative.
_BASE_FORMATION_PROB: float = 0.05
_FORMATION_PROB_CAP: float = 0.25

# Per-existing-dating-edge transition probability + 50/50 split between
# the two outcomes. 20% means a typical multi-year dating spell sees
# either a clean break or a romance escalation within a few ticks.
_TRANSITION_PROB: float = 0.20

# Upgrade deltas. +20 affection lands the edge solidly in family-warm
# territory; +10 romance is enough that downstream weaver code reads
# the edge as "in love" rather than "fond of".
_UPGRADE_AFF_BUMP: float = 20.0
_UPGRADE_ROMANCE_BUMP: float = 10.0

# History-kind markers. Searched via exact match so a future kind name
# collision in another agent stays isolated.
_DATING_KIND: str = "dating"
_DATING_END_KIND: str = "dating_end"
_MARRIAGE_KIND: str = "marriage"
_ROMANCE_KIND: str = "romance"


class DatingAgent(AgentBase):
    """Owns light romance pre-marriage: tag, dissolve, or upgrade dating edges.

    Tick order on each call:
      1. Process existing dating-tagged outgoing edges. Each rolls
         ``_TRANSITION_PROB`` for a state change; on hit, a fair coin
         picks dissolve vs. upgrade. Edges already carrying a
         ``marriage`` kind are skipped — FamilyAgent owns those.
      2. Roll a fresh-tag probability scaled by openness + extraversion.
         On hit, pick a random adult NPC outgoing edge with no prior
         dating or marriage marker and stamp it ``dating``.

    Each transition emits a ``category='social'`` Event so the
    consequence ripple system and narrative weaver can react.
    """

    name = "dating"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        from aetherweave.simulation.relationship_annual import active_journey
        from aetherweave.simulation.personal_contracts import is_married
        if active_journey(world):
            return []
        rng = rng_factory("dating")
        prot = world.protagonist()
        age = year - prot.birth_year
        min_age = 18 if world.schema_version >= 2 else _AGE_MIN
        if not (min_age <= age <= _AGE_MAX):
            return []
        if world.schema_version >= 2 and is_married(prot,world):
            return []

        events: list[Event] = []

        # 1. Transitions on pre-existing dating edges. Snapshot first so
        # newly-tagged edges from step 2 can't immediately transition.
        for partner_id, rel in _existing_dating_edges(world):
            if rng.random() >= _TRANSITION_PROB:
                continue
            if rng.random() < 0.5:
                events.append(self._dissolve(world, partner_id, rel, year))
            else:
                events.append(self._upgrade(world, partner_id, rel, year))

        # 2. Maybe start a new dating thread. Emotional gate: anger or
        # disgust cut the rate (you're not in a state to meet someone
        # new); joy + anticipation lift it. Modifier bounded so it
        # can swing prob by at most ~±0.06 — emotion biases, doesn't
        # gate. (Stored separately so the trait-based curve is
        # auditable independently of mood.)
        prob = _formation_probability(prot.traits.openness, prot.traits.extraversion)
        emo = prot.emotions
        emo_modifier = (emo.joy + emo.anticipation) * 0.04 - (emo.anger + emo.disgust) * 0.05
        prob = max(0.0, min(_FORMATION_PROB_CAP, prob + emo_modifier))
        if rng.random() < prob:
            new_event = self._maybe_start_dating(world, year, rng)
            if new_event is not None:
                events.append(new_event)

        return events

    # ------------------------------------------------------------------
    # Transitions on existing dating edges
    # ------------------------------------------------------------------

    @staticmethod
    def _dissolve(
        world: WorldState,
        partner_id: str,
        rel: Relationship,
        year: int,
    ) -> Event:
        """Mark the protagonist→partner edge as a closed dating thread.

        We append a ``dating_end`` history entry rather than scrubbing the
        prior ``dating`` marker so the timeline stays auditable. Future
        scanners (e.g. _has_dating_or_marriage) treat dissolved edges as
        eligible for re-tagging.
        """
        prot = world.protagonist()
        rel.history.append({
            "year": year,
            "kind": _DATING_END_KIND,
            "delta_aff": 0.0,
            "delta_trust": 0.0,
            "summary": "dating ended",
        })
        world.graph.upsert(rel)
        partner = world.characters.get(partner_id)
        partner_name = partner.name if partner is not None else "their partner"
        return Event(
            year=year,
            category="social",
            title=f"Stopped seeing {partner_name}",
            description=f"{prot.name} and {partner_name} drift apart.",
            involved=[partner_id],
            tags=["social", "dating", "dating_end"],
            ripple_horizon=2, origin="agent:dating",
        )

    @staticmethod
    def _upgrade(
        world: WorldState,
        partner_id: str,
        rel: Relationship,
        year: int,
    ) -> Event:
        """Escalate a dating thread to a romance, bumping affection + romance."""
        prot = world.protagonist()
        rel.affection = max(-100.0, min(100.0, rel.affection + _UPGRADE_AFF_BUMP))
        rel.romance = max(-100.0, min(100.0, rel.romance + _UPGRADE_ROMANCE_BUMP))
        rel.history.append({
            "year": year,
            "kind": _ROMANCE_KIND,
            "delta_aff": _UPGRADE_AFF_BUMP,
            "delta_trust": 0.0,
            "summary": "dating deepens into romance",
        })
        world.graph.upsert(rel)
        partner = world.characters.get(partner_id)
        partner_name = partner.name if partner is not None else "their partner"
        return Event(
            year=year,
            category="social",
            title=f"Falling for {partner_name}",
            description=f"{prot.name} and {partner_name} grow closer — dating becomes romance.",
            involved=[partner_id],
            tags=["social", "dating", "romance"],
            ripple_horizon=3, origin="agent:dating",
        )

    # ------------------------------------------------------------------
    # New dating thread
    # ------------------------------------------------------------------

    def _maybe_start_dating(
        self,
        world: WorldState,
        year: int,
        rng: random.Random,
    ) -> Event | None:
        """Pick a random eligible adult NPC edge and tag it ``dating``.

        Eligibility: protagonist→NPC outgoing edge, NPC alive + adult,
        and the edge has no prior ``dating`` or ``marriage`` kind in
        history. Returns None when no eligible edge exists.
        """
        eligible = _eligible_npc_edges(world, year)
        if not eligible:
            return None
        partner_id, rel = rng.choice(eligible)
        rel.history.append({
            "year": year,
            "kind": _DATING_KIND,
            "delta_aff": 0.0,
            "delta_trust": 0.0,
            "summary": "started dating",
        })
        world.graph.upsert(rel)
        prot = world.protagonist()
        partner = world.characters.get(partner_id)
        partner_name = partner.name if partner is not None else "their partner"
        return Event(
            year=year,
            category="social",
            title=f"Started dating {partner_name}",
            description=f"{prot.name} starts seeing {partner_name}.",
            involved=[partner_id],
            tags=["social", "dating", "dating_start"],
            ripple_horizon=3, origin="agent:dating",
        )


# ----------------------------------------------------------------------
# Module-level helpers
# ----------------------------------------------------------------------


def _formation_probability(openness: float, extraversion: float) -> float:
    """Compute the per-tick new-dating probability.

    ``0.05 * (1 + max(0, openness)) * (1 + max(0, extraversion))``
    clamped to ``[0, _FORMATION_PROB_CAP]``.
    """
    raw = (
        _BASE_FORMATION_PROB
        * (1.0 + max(0.0, openness))
        * (1.0 + max(0.0, extraversion))
    )
    return max(0.0, min(_FORMATION_PROB_CAP, raw))


def _existing_dating_edges(world: WorldState) -> list[tuple[str, Relationship]]:
    """Snapshot of protagonist→NPC outgoing edges currently in a live dating
    thread — last ``dating`` kind is not followed by a ``dating_end``,
    ``romance``, or ``marriage`` kind.
    """
    from aetherweave.simulation.relationship_annual import journey_pair
    pid = world.protagonist_id
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    out: list[tuple[str, Relationship]] = []
    for (a, b), rel in world.graph.edges.items():
        if a != pid or journey_pair(world, a, b) or excludes_romance(world.graph, tree, a, b):
            continue
        if not _is_active_dating(rel):
            continue
        if world.schema_version >= 2:
            # A previously invalid marker must not be upgraded into a second
            # relationship. Preserve old history without inventing a breakup.
            from aetherweave.agents.family import known_union_partners, _is_married
            npc=world.characters.get(b)
            if (npc is None or npc.death_year is not None or world.current_year-npc.birth_year<18
                    or _is_married(world.characters[pid],world) or _is_married(npc,world)
                    or known_union_partners(world,pid)-{b} or known_union_partners(world,b)-{pid}):
                continue
        out.append((b, rel))
    return out


def _is_active_dating(rel: Relationship) -> bool:
    """True iff the edge has a ``dating`` kind that hasn't been closed.

    Closure markers, in priority order, are ``dating_end``, ``romance``,
    and ``marriage``. The last ``dating`` entry must come AFTER the last
    closure entry for the thread to count as live.
    """
    last_dating: int = -1
    last_closure: int = -1
    for idx, h in enumerate(rel.history):
        kind = h.get("kind", "")
        if kind == _DATING_KIND:
            last_dating = idx
        elif kind in (_DATING_END_KIND, _ROMANCE_KIND, _MARRIAGE_KIND):
            last_closure = idx
    return last_dating > last_closure


def _eligible_npc_edges(world: WorldState, year: int) -> list[tuple[str, Relationship]]:
    """Adult-NPC outgoing edges with no prior dating or marriage marker.

    Stable ordering by target id so ``rng.choice`` reproduces under the
    same seed even though the underlying dict iteration is insertion-
    ordered.
    """
    from aetherweave.simulation.relationship_annual import journey_pair
    pid = world.protagonist_id
    if world.schema_version >= 2:
        from aetherweave.agents.family import known_union_partners, _is_married
        prot=world.protagonist()
        if (prot.death_year is not None or year-prot.birth_year<18
                or _is_married(prot,world) or known_union_partners(world,pid)):
            return []
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    out: list[tuple[str, Relationship]] = []
    for (a, b), rel in world.graph.edges.items():
        if a != pid or journey_pair(world, a, b) or excludes_romance(world.graph, tree, a, b):
            continue
        npc = world.characters.get(b)
        if npc is None or npc.is_protagonist:
            continue
        if npc.death_year is not None:
            continue
        age = year - npc.birth_year
        if age < _NPC_ADULT_AGE_MIN:
            continue
        if world.schema_version >= 2 and (_is_married(npc,world)
                or known_union_partners(world,b) or world.graph.get(b,pid) is None):
            continue
        if _has_dating_or_marriage(rel):
            continue
        out.append((b, rel))
    out.sort(key=lambda kv: kv[0])
    return out


def _has_dating_or_marriage(rel: Relationship) -> bool:
    """True if the edge has ever carried a ``dating`` or ``marriage`` marker."""
    for h in rel.history:
        kind = h.get("kind", "")
        if kind in (_DATING_KIND, _MARRIAGE_KIND):
            return True
    return False


__all__ = ["DatingAgent"]
