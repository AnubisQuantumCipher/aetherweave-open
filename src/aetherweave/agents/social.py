"""SocialAgent — relationship graph slice of the per-year tick.

Owns three concerns the engine previously left to the bare graph:

  1. Tick the relationship graph (decay + spontaneous interaction). The
     engine's inline call to ``ws.graph.tick(year, rng_social)`` moves
     here once the agent is registered.
  2. Form new social ties with procedurally-generated peers. The
     probability rises with extraversion + openness; even a low-trait
     protagonist meets an occasional new face.
  3. Propagate gossip when a salient protagonist-involved event lands
     in the current tick. Affected peers see tiny affection/trust
     deltas via update_from_event, plus a 'gossip' event is emitted
     so the consequence agent can react.
  4. Seed a romantic edge between ages 22..38 if the protagonist has
     no current partner edge — a low-prob path that lets long-form
     family/partner systems bootstrap before FamilyAgent lands.

Determinism: every random draw goes through ``rng_factory("social")``.
"""
from __future__ import annotations

import random
from typing import Literal

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models.family import FamilyTree, excludes_romance
from aetherweave.models import (
    Character,
    Event,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.simulation.relationship_annual import active_journey
from aetherweave.procedural import backstory, random_name, random_surname

# Cap one-liner backstory length so a runaway grammar expansion can't
# blow Character.goals[0] into a wall of text the UI has to truncate.
_BACKSTORY_MAX_CHARS = 200
# State-machine depth picked to land 1-2 sentence backstories — matches
# the procedural grammar's natural sentence cadence.
_BACKSTORY_DEPTH = 3


# Base annual probability of meeting a new person; modulated by traits.
# A protagonist with neutral traits sits at ~12%; high extraversion +
# openness pushes ~35%; deeply introverted ~3%.
_BASE_NEW_TIE_PROB = 0.12
_EXTRAVERSION_COEF = 0.10
_OPENNESS_COEF = 0.05

# Cap so a single protagonist can't generate dozens of fresh ties in one
# year — emergent realism beats numbers-go-up.
_MAX_NEW_TIES_PER_YEAR = 2

# Romantic seed window + low base prob. Trait-modulated.
_ROMANCE_AGE_MIN = 22
_ROMANCE_AGE_MAX = 38
_BASE_ROMANCE_PROB = 0.06
_ROMANCE_TRAIT_COEF = 0.04  # extraversion + agreeableness blend

# Procedural title pool for new-tie events. Keeps the 'social/new_tie'
# tag stable (filters/queries depend on it) while giving consecutive
# years and consecutive peers visibly different prose. Chosen so the
# title reads naturally with the peer's first name appended.
_NEW_TIE_TITLE_TEMPLATES: tuple[str, ...] = (
    "Made a new connection",
    "Crossed paths with {name}",
    "Struck up a friendship with {name}",
    "Met {name}",
    "Got to know {name}",
    "Fell into conversation with {name}",
    "Found common ground with {name}",
    "Became acquainted with {name}",
)

# High-salience threshold for gossip propagation. Events tagged as
# trauma/promo/fire/scandal/marriage/death usually clear this bar.
_HIGH_SALIENCE_TAGS: frozenset[str] = frozenset({
    "promo", "fire", "pivot", "scandal", "trauma", "loss",
    "marriage", "divorce", "diagnosis", "achievement",
})
# Categories that always count as protagonist-salient regardless of tags.
_HIGH_SALIENCE_CATEGORIES: frozenset[str] = frozenset({
    "family", "chaos",
})


class SocialAgent(AgentBase):
    """Owns the relationship graph + gossip + opportunistic NPC seeding.

    Runs AFTER biology/career so career events emitted this tick are
    visible in ``ws.event_log`` (the Director appends each agent's
    events as they arrive) and can be gossiped to peers.
    """

    name = "social"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("social")
        events: list[Event] = []

        # 1. Graph maintenance — the slice the engine used to own.
        world.graph.tick(year, rng)

        prot = world.protagonist()
        age = year - prot.birth_year

        restricted = False
        if world.schema_version >= 2:
            from aetherweave.simulation.life_context import derive_life_context
            restricted = derive_life_context(world).status in {"incarcerated", "hospitalized", "deceased"}

        # 2. New-tie formation. Only when reasonable (age >= 5 — toddlers
        # don't roll the friendship dice on their own).
        if age >= 5 and not restricted:
            events.extend(self._maybe_form_new_ties(world, year, rng))

        # 3. Gossip propagation on high-salience events from THIS tick.
        events.extend(self._propagate_gossip(world, year, rng))

        # 4. Romantic seed (low-prob bootstrap before FamilyAgent).
        if _ROMANCE_AGE_MIN <= age <= _ROMANCE_AGE_MAX and not restricted:
            romance = self._maybe_seed_romance(world, year, rng)
            if romance is not None:
                events.append(romance)

        return events

    # ------------------------------------------------------------------
    # 2. New-tie formation
    # ------------------------------------------------------------------

    def _maybe_form_new_ties(
        self,
        world: WorldState,
        year: int,
        rng: random.Random,
    ) -> list[Event]:
        prot = world.protagonist()
        prob = self._new_tie_probability(prot.traits)
        # Emotion gate: joy + anticipation lift the social rate; sadness +
        # disgust cut it. Modifier bounded so emotion biases — doesn't
        # gate. A grieving protagonist isn't out making new friends; a
        # joyful one is.
        emo = prot.emotions
        emo_modifier = (emo.joy + emo.anticipation) * 0.07 - (emo.sadness + emo.disgust) * 0.06
        prob = max(0.0, min(0.65, prob + emo_modifier))
        out: list[Event] = []
        for _ in range(_MAX_NEW_TIES_PER_YEAR):
            if rng.random() >= prob:
                continue
            peer = self._generate_peer(world, year, rng)
            world.characters[peer.id] = peer
            # Bidirectional warm-but-shallow starting edges.
            for src, dst in ((prot.id, peer.id), (peer.id, prot.id)):
                world.graph.upsert(Relationship(
                    from_id=src,
                    to_id=dst,
                    affection=rng.uniform(10.0, 40.0),
                    trust=rng.uniform(25.0, 55.0),
                    last_interact_year=year,
                    salience=rng.uniform(1.2, 2.0),
                ))
            # Procedural title variation — same seed reproduces, but
            # consecutive years/peers don't repeat verbatim. The first
            # name only (split on whitespace) keeps the title compact.
            first_name = peer.name.split(" ", 1)[0] if peer.name else "someone"
            title_template = rng.choice(_NEW_TIE_TITLE_TEMPLATES)
            title = title_template.format(name=first_name)
            out.append(Event(
                year=year,
                category="social",
                title=title,
                description=f"{prot.name} meets {peer.name}.",
                involved=[peer.id],
                tags=["social", "new_tie"],
                ripple_horizon=0, origin="agent:social",
            ))
        return out

    @staticmethod
    def _new_tie_probability(traits: TraitVector) -> float:
        """Clamp to [0.0, 0.65] so even a maxed-out extravert can't beat
        every roll — and a depressed introvert still gets a sliver of
        chance.
        """
        raw = (
            _BASE_NEW_TIE_PROB
            + _EXTRAVERSION_COEF * max(0.0, traits.extraversion)
            + _OPENNESS_COEF * max(0.0, traits.openness)
        )
        return max(0.0, min(0.65, raw))

    @staticmethod
    def _generate_peer(world: WorldState, year: int, rng: random.Random) -> Character:
        """Build a fresh NPC: cohort-adjacent birth year, mixed traits.

        ID is unique-by-construction: ``peer_<year>_<n>`` where ``n``
        increments past any existing peer for the same year.
        """
        prot = world.protagonist()
        existing = [
            cid for cid in world.characters
            if cid.startswith(f"peer_{year}_")
        ]
        idx = len(existing)
        gender: Literal["m", "f"] = rng.choice(["m", "f"])
        # Cohort drift wider than childhood friends — could be older
        # colleagues, younger mentees, etc.
        birth_offset = rng.randint(-15, 15)
        peer_id = f"peer_{year}_{idx}"
        return Character(
            id=peer_id,
            name=f"{random_name(rng, gender)} {random_surname(rng)}",
            birth_year=min(year - 18, max(1800, prot.birth_year + birth_offset)),
            traits=TraitVector(
                openness=rng.uniform(-1.0, 1.5),
                conscientiousness=rng.uniform(-1.0, 1.5),
                extraversion=rng.uniform(-1.0, 1.5),
                agreeableness=rng.uniform(-1.0, 1.5),
                neuroticism=rng.uniform(-1.0, 1.5),
                risk_tolerance=rng.uniform(-1.5, 1.5),
            ),
            goals=[_one_line_backstory(peer_id, rng)],
        )

    # ------------------------------------------------------------------
    # 3. Gossip propagation
    # ------------------------------------------------------------------

    def _propagate_gossip(
        self,
        world: WorldState,
        year: int,
        rng: random.Random,
    ) -> list[Event]:
        """Scan event_log for THIS-tick events involving the protagonist;
        for each salient one, walk a small slice of mutual contacts and
        nudge their affection/trust.

        Returns one synthetic 'gossip_spread' event per salient source so
        ConsequenceAgent can register a ripple downstream if needed.
        """
        prot = world.protagonist()
        out: list[Event] = []
        # Filter to current-year events involving the protagonist. A
        # protagonist-emitted career event has empty involved[] by
        # default — those still count, because the protagonist IS the
        # subject. Inclusion rule: year matches AND (no involved OR
        # protagonist in involved).
        for ev in world.event_log:
            if ev.year != year:
                continue
            if ev.involved and prot.id not in ev.involved:
                continue
            if not self._is_high_salience(ev):
                continue
            # The graph helper returns the affected peer list with a
            # decayed valence per peer.
            valence = self._event_valence(ev)
            affected = world.graph.propagate_gossip(
                from_id=prot.id,
                event_summary=ev.title,
                valence=valence,
                reach=3,
            )
            if not affected:
                continue
            for peer_id, peer_valence in affected:
                # Skip self-loops just in case propagate_gossip ever does.
                if peer_id == prot.id:
                    continue
                # Tiny affection/trust deltas — gossip nudges, doesn't
                # rewrite. Sign of valence carries the direction.
                world.graph.update_from_event(
                    from_id=peer_id,
                    to_id=prot.id,
                    year=year,
                    kind="gossip",
                    delta_aff=peer_valence * 1.5 + (rng.random() - 0.5) * 0.3,
                    delta_trust=peer_valence * 0.8,
                    summary=f"heard about: {ev.title}",
                )
            out.append(Event(
                year=year,
                category="social",
                title=f"Word spreads: {ev.title}",
                description=(
                    f"News of {ev.title.lower()} reaches {len(affected)} of "
                    f"{prot.name}'s peers."
                ),
                involved=[pid for pid, _ in affected],
                tags=["social", "gossip", "ripple_seed"],
                ripple_horizon=2, origin="agent:social",
            ))
        return out

    @staticmethod
    def _is_high_salience(ev: Event) -> bool:
        if ev.category in _HIGH_SALIENCE_CATEGORIES:
            return True
        return bool(set(ev.tags) & _HIGH_SALIENCE_TAGS)

    @staticmethod
    def _event_valence(ev: Event) -> float:
        """Coarse valence in [-1.0, 1.0] inferred from impacts + tags.

        Positive: promo, achievement, marriage. Negative: fire, scandal,
        trauma, diagnosis. Default 0.0 → no gossip pressure either way.
        """
        positive = {"promo", "achievement", "marriage", "hire"}
        negative = {"fire", "scandal", "trauma", "loss", "diagnosis", "divorce"}
        if set(ev.tags) & positive:
            return 0.45
        if set(ev.tags) & negative:
            return -0.55
        # Fall back to a small signal from vitality/performance impacts.
        delta = ev.impacts.get("performance_score", 0.0) - ev.impacts.get("stress_load", 0.0)
        return max(-1.0, min(1.0, delta))

    # ------------------------------------------------------------------
    # 4. Romantic seed
    # ------------------------------------------------------------------

    def _maybe_seed_romance(
        self,
        world: WorldState,
        year: int,
        rng: random.Random,
    ) -> Event | None:
        """Low-prob bootstrap of a romantic edge. No-op if one already exists.

        Skips entirely if any outgoing edge from the protagonist already
        carries the 'romantic' history kind — the canonical marker until
        FamilyAgent owns partner state explicitly.
        """
        prot = world.protagonist()
        if active_journey(world) or self._has_romantic_partner(world):
            return None
        prob = self._romance_probability(prot.traits)
        if rng.random() >= prob:
            return None

        partner = self._generate_partner(world, year, rng)
        world.characters[partner.id] = partner
        # Bidirectional romantic edge — warmer + more trusting than a
        # casual new tie, marked via history kind='romantic_start'.
        for src, dst in ((prot.id, partner.id), (partner.id, prot.id)):
            world.graph.update_from_event(
                from_id=src,
                to_id=dst,
                year=year,
                kind="romantic_start",
                delta_aff=rng.uniform(45.0, 70.0),
                delta_trust=rng.uniform(35.0, 55.0),
                summary="began a relationship",
            )
        return Event(
            year=year,
            category="family",
            title="Began a relationship",
            description=f"{prot.name} starts seeing {partner.name}.",
            involved=[partner.id],
            tags=["family", "romance", "partner_seed"],
            ripple_horizon=4, origin="agent:social",
        )

    @staticmethod
    def _romance_probability(traits: TraitVector) -> float:
        raw = (
            _BASE_ROMANCE_PROB
            + _ROMANCE_TRAIT_COEF * max(0.0, traits.extraversion)
            + _ROMANCE_TRAIT_COEF * max(0.0, traits.agreeableness)
        )
        return max(0.0, min(0.35, raw))

    @staticmethod
    def _has_romantic_partner(world: WorldState) -> bool:
        """Detect a romantic edge by scanning history for romantic_start
        without a later romantic_end. Tolerant of missing history.
        """
        pid = world.protagonist_id
        if world.schema_version >= 2:
            from aetherweave.agents.family import known_union_partners
            if ("marriage_year" in world.protagonist().values_alignment
                    or known_union_partners(world, pid)):
                return True
        tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
        for (a, b), rel in world.graph.edges.items():
            if a != pid or excludes_romance(world.graph, tree, a, b):
                continue
            kinds = [h.get("kind", "") for h in rel.history]
            if "romantic_start" in kinds and "romantic_end" not in kinds:
                return True
        return False

    @staticmethod
    def _generate_partner(world: WorldState, year: int, rng: random.Random) -> Character:
        prot = world.protagonist()
        gender: Literal["m", "f"] = rng.choice(["m", "f"])
        # Partners cluster closer in age than generic peers.
        birth_offset = rng.randint(-6, 6)
        partner_id = f"partner_{year}_{prot.id}"
        return Character(
            id=partner_id,
            name=f"{random_name(rng, gender)} {random_surname(rng)}",
            birth_year=min(year - 18, max(1800, prot.birth_year + birth_offset)),
            traits=TraitVector(
                openness=rng.uniform(-0.8, 1.5),
                conscientiousness=rng.uniform(-0.5, 1.5),
                extraversion=rng.uniform(-0.5, 1.5),
                agreeableness=rng.uniform(-0.3, 1.6),
                neuroticism=rng.uniform(-1.0, 1.2),
                risk_tolerance=rng.uniform(-1.0, 1.0),
            ),
            goals=[_one_line_backstory(partner_id, rng)],
        )


def _one_line_backstory(npc_id: str, rng: random.Random) -> str:
    """Render a length-capped one-line backstory for a freshly-spawned NPC.

    Routed through the shared procedural grammar so every new NPC carries
    a stable, varied opener that downstream weaver/UI paths can surface.
    """
    raw = backstory(npc_id, rng=rng, depth=_BACKSTORY_DEPTH)
    if len(raw) <= _BACKSTORY_MAX_CHARS:
        return raw
    # Re-terminate so the truncated tail still reads as a sentence.
    return raw[: _BACKSTORY_MAX_CHARS - 1].rstrip() + "."


__all__ = ["SocialAgent"]
