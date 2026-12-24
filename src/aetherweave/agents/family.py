"""FamilyAgent — partner formation, children, parent aging, inheritance.

Owns the long-horizon family slice that ConsequenceAgent + SocialAgent
intentionally don't touch:

  1. Partner formation. If SocialAgent (or an earlier seed) put a
     romantic edge in place, FamilyAgent watches its trust/affection
     trajectory; after 2-4 years of growth without an explicit end the
     pair marries. Emits a ``category='family'`` Event with tag
     ``marriage`` and records the marriage on the protagonist via
     ``values_alignment['marriage_year']`` (a numeric flag — values_
     alignment is the existing per-character free-form dict, so we
     avoid widening the Character schema for one boolean).

  2. Children. After marriage, a low yearly probability gated by a
     ``family_orientation`` proxy (agreeableness + traditionalism mapped
     into [0, 1]) births a child Character. Traits are blended from the
     parents via TraitVector.heritability_blend with a seeded RNG so
     reruns reproduce. Parent-child edges go into the graph with high
     affection/trust + a ``parent_child`` history kind.

  3. Inheritance. When a parent dies (BiologyAgent emits the Death event
     via the protagonist mortality path; for NPCs we run a deterministic
     mortality check here against the same rule), the protagonist gets a
     loss event. Legacy rules also recorded a wealth_proxy bump; corrected
     rules do not claim estate transfers without a real accounting operation.

Determinism: every draw routes through ``rng_factory("family")``. Child
blending uses a fresh random.Random seeded from the family stream so
the heritability noise is reproducible.

Salience filter: when the FamilyAgent runs NPC mortality it processes
only characters that have a salient edge to the protagonist (salience
> 1.0) — same threshold the engine's social_support rule uses. This
keeps compute bounded even as new ties form.
"""
from __future__ import annotations

import random

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models.family import FamilyTree, excludes_romance
from aetherweave.models import (
    Character,
    Event,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.models.health import HealthState
from aetherweave.simulation.relationship_annual import active_journey, include_journey_participant
from aetherweave.procedural import backstory, random_name, random_surname
from aetherweave.simulation.rules import mortality_probability, resolve_cause
from aetherweave.utils.rng import stable_hash32

# Cap one-liner backstory length so a runaway grammar expansion can't
# blow Character.goals[0] into a wall of text the UI has to truncate.
_BACKSTORY_MAX_CHARS = 200
_BACKSTORY_DEPTH = 3

# Trust/affection thresholds for marriage. We watch the protagonist→
# partner edge specifically (directional) so an absent-but-listed
# partner can't accidentally trigger.
_MARRIAGE_TRUST_MIN = 60.0
_MARRIAGE_AFFECTION_MIN = 55.0
# Min/max years from the romantic_start history kind before marriage
# can fire. Empirical range — fast enough that a 70-year life sees the
# event, slow enough that it doesn't feel automatic.
_MARRIAGE_MIN_GROWTH_YEARS = 2
_MARRIAGE_MAX_GROWTH_YEARS = 4

# Per-year child probability AFTER marriage, BEFORE family_orientation
# scaling. With orientation in [0, 1] the effective probability lands
# in [0.0, 0.22] per year — across ~15 fertile years that's roughly
# 0-3 children, matching the realism band the spec calls for. Bumped
# from 0.18 → 0.22 so a mid-orientation protagonist who marries late
# (35+) doesn't end the life with the "Long Marriage" ribbon and
# zero children blocking dynasty continuation.
_BASE_CHILD_PROB = 0.22
# Window in which children are biologically/socially plausible. The
# upper cap is wide on purpose — adoption + late-life options exist
# in real life and the trait gate trims further. Extended 45 → 48 to
# cover late marriages that previously ran out of fertile years.
_CHILD_AGE_MIN = 22
_CHILD_AGE_MAX = 48
# First-child boost: married couples without children have a higher
# annual probability than the steady-state rate (real demographics
# concentrate first births in the first ~5 years of marriage). Applied
# when no living direct children exist yet AND the marriage has had a
# year to settle.
_FIRST_CHILD_MULTIPLIER = 1.6
_FIRST_CHILD_BOOST_MIN_MARRIAGE_YEARS = 1

# Inheritance bump (added to ``values_alignment['wealth_proxy']`` since
# CareerState has no wealth field yet). Small — a parent's estate
# doesn't define the protagonist's life.
_INHERITANCE_WEALTH_BUMP = 0.05

# Salience floor for NPC processing. Mirrors engine._protagonist_support.
_NPC_SALIENCE_FLOOR = 1.0
# Cap on how many salient NPCs we process per tick for non-protagonist
# work (mortality). Keeps compute bounded as new ties form across a life.
_MAX_NPC_PER_TICK = 20


class FamilyAgent(AgentBase):
    """Owns marriage, children, parent aging, inheritance."""

    name = "family"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng = rng_factory("family")
        events: list[Event] = []

        prot = world.protagonist()
        age = year - prot.birth_year

        # 1. Marriage — only meaningful if the protagonist isn't already married.
        if not active_journey(world) and not _is_married(prot,world):
            marriage = self._maybe_marriage(world, year, age, rng)
            if marriage is not None:
                events.append(marriage)

        # 2. Children — gated by marriage + age window + orientation.
        if not active_journey(world) and _is_married(prot,world) and _CHILD_AGE_MIN <= age <= _CHILD_AGE_MAX:
            child = self._maybe_child(world, year, rng)
            if child is not None:
                events.append(child)

        # 3. NPC mortality + inheritance. We process salient ties only.
        events.extend(self._tick_npc_mortality(world, year, rng))

        return events

    # ------------------------------------------------------------------
    # 1. Marriage
    # ------------------------------------------------------------------

    def _maybe_marriage(
        self,
        world: WorldState,
        year: int,
        age: int,
        rng: random.Random,
    ) -> Event | None:
        prot = world.protagonist()
        if active_journey(world):
            return None
        partner_id = _current_partner_id(world)
        if partner_id is None:
            return None

        if world.schema_version >= 2:
            partner = world.characters.get(partner_id)
            if (partner is None or partner.death_year is not None or age < 18
                    or year - partner.birth_year < 18 or _is_married(partner,world)
                    or known_union_partners(world, partner_id) - {prot.id}):
                return None

        edge = world.graph.get(prot.id, partner_id)
        if edge is None:
            return None

        start_year = _romantic_start_year(edge)
        if start_year is None:
            return None
        years_together = year - start_year
        if years_together < _MARRIAGE_MIN_GROWTH_YEARS:
            return None
        # Soft gate: a sub-threshold pair can still marry if they've been
        # together past the max growth window (long-term stability beats
        # raw warmth), but never before that window closes.
        sub_threshold = (
            edge.trust < _MARRIAGE_TRUST_MIN
            or edge.affection < _MARRIAGE_AFFECTION_MIN
        )
        if sub_threshold and years_together < _MARRIAGE_MAX_GROWTH_YEARS:
            return None

        # Probability ramps linearly between the min and max growth
        # windows, capped at 0.7 so even strong partnerships don't
        # always marry on the first eligible year.
        ramp = max(0.0, min(1.0, (years_together - _MARRIAGE_MIN_GROWTH_YEARS) /
                              max(1, _MARRIAGE_MAX_GROWTH_YEARS - _MARRIAGE_MIN_GROWTH_YEARS)))
        prob = 0.25 + 0.45 * ramp
        if rng.random() >= prob:
            return None

        # Record the marriage on both directional edges + on the
        # protagonist's values_alignment dict (free-form by design).
        for src, dst in ((prot.id, partner_id), (partner_id, prot.id)):
            world.graph.update_from_event(
                from_id=src,
                to_id=dst,
                year=year,
                kind="marriage",
                delta_aff=10.0,
                delta_trust=8.0,
                summary="married",
            )
        prot.values_alignment["marriage_year"] = float(year)
        prot.values_alignment["partner_id_hash"] = float(stable_hash32(partner_id) % 100000)

        partner = world.characters.get(partner_id)
        if world.schema_version >= 2 and partner is not None:
            partner.values_alignment["marriage_year"] = float(year)
            partner.values_alignment["partner_id_hash"] = float(stable_hash32(prot.id) % 100000)
        partner_name = partner.name if partner is not None else "their partner"
        return Event(
            year=year,
            category="family",
            title="Married",
            description=f"{prot.name} marries {partner_name}.",
            involved=[partner_id, prot.id],
            actor_id=prot.id,
            tags=["family", "marriage"],
            ripple_horizon=3, origin="agent:family",
        )

    # ------------------------------------------------------------------
    # 2. Children
    # ------------------------------------------------------------------

    def _maybe_child(
        self,
        world: WorldState,
        year: int,
        rng: random.Random,
    ) -> Event | None:
        prot = world.protagonist()
        # A negotiated marriage never authorizes the legacy fertility roll.
        from aetherweave.simulation.life_extensions import pending_for
        if active_journey(world) or pending_for(world,prot.id):
            return None
        orientation = _family_orientation(prot.traits)
        prob = _BASE_CHILD_PROB * orientation
        # First-child boost: married couples without children have an
        # elevated annual probability for the first 5+ years of
        # marriage. Without this, a late marriage (35+) frequently
        # ends with zero kids — earning the "Long Marriage" ribbon
        # while blocking continue_as_child. With the boost, ~87% of
        # mid-orientation late marriages yield at least one child
        # over a 10-year fertile window.
        existing_kids = _children_of(world, prot.id)
        marriage_year = prot.values_alignment.get("marriage_year")
        if (
            not existing_kids
            and marriage_year is not None
            and year - int(marriage_year) >= _FIRST_CHILD_BOOST_MIN_MARRIAGE_YEARS
        ):
            prob *= _FIRST_CHILD_MULTIPLIER
        if rng.random() >= prob:
            return None

        partner_id = _current_partner_id(world)
        partner = world.characters.get(partner_id) if partner_id else None
        if partner_id is None and any(
            a == prot.id and any(h.get("kind") == "romantic_start" for h in rel.history)
            for (a, _), rel in world.graph.edges.items()
        ):
            # A legacy invalid romantic edge must not create an unrelated
            # child by pretending the recorded partner never existed.
            return None
        if world.schema_version >= 2:
            if partner is None:
                # A known union cannot silently be replaced by an unnamed partner.
                # An independently recorded anonymous NPC marriage has no person ID.
                if "npc_partner_hash" not in prot.values_alignment or known_union_partners(world, prot.id):
                    return None
            elif (partner.death_year is not None or year - partner.birth_year < 18
                  or "npc_partner_hash" in partner.values_alignment
                  or known_union_partners(world, partner.id) - {prot.id}):
                return None
        partner_traits = partner.traits if partner is not None else TraitVector()

        return self._create_child(world,year,rng,partner_id,partner_traits)

    def _create_child(self, world, year, rng, partner_id, partner_traits):
        prot = world.protagonist()
        # Seed a fresh RNG for trait blending so heritability noise
        # reproduces. Salt with (year, child index) so multiple children
        # in the same lineage don't collide.
        existing_kids = _children_of(world, prot.id)
        child_idx = len(existing_kids)
        if world.schema_version >= 2:
            child_idx = len(FamilyTree.from_graph(world.graph, character_ids=world.characters)
                            .children_of(prot.id))
        blend_rng = random.Random(
            (world.seed ^ (year << 12) ^ (child_idx + 1) ^ 0xC81D) & 0xFFFFFFFF
        )
        traits = _blend_traits(prot.traits, partner_traits, blend_rng)

        # Build the child. ID is unique-by-construction.
        gender = rng.choice(["m", "f"])
        surname = prot.name.rsplit(" ", 1)[-1] if " " in prot.name else random_surname(rng)
        child_id = f"child_{year}_{child_idx}_{prot.id}"
        if child_id in world.characters:
            raise ValueError("Birth identity already exists.")
        child = Character(
            id=child_id,
            name=f"{random_name(rng, gender)} {surname}",
            birth_year=year,
            traits=traits,
            health=HealthState(),  # explicit default — newborn baseline
            goals=[_one_line_backstory(child_id, rng)],
        )
        world.characters[child_id] = child

        # Parent-child edges (bidirectional) with warm starting stats.
        for src, dst in ((prot.id, child_id), (child_id, prot.id)):
            world.graph.upsert(Relationship(
                from_id=src,
                to_id=dst,
                affection=rng.uniform(70.0, 90.0),
                trust=rng.uniform(75.0, 95.0),
                last_interact_year=year,
                salience=rng.uniform(2.5, 4.0),
                history=[{
                    "year": year,
                    "kind": "parent_child" if dst == child_id else "child_parent",
                    "delta_aff": 0.0,
                    "delta_trust": 0.0,
                    "summary": "parent-child bond formed at birth",
                }],
            ))
        # Same edge between partner and child if partner exists.
        if partner_id is not None:
            for src, dst in ((partner_id, child_id), (child_id, partner_id)):
                world.graph.upsert(Relationship(
                    from_id=src,
                    to_id=dst,
                    affection=rng.uniform(70.0, 90.0),
                    trust=rng.uniform(75.0, 95.0),
                    last_interact_year=year,
                    salience=rng.uniform(2.5, 4.0),
                    history=[{
                        "year": year,
                        "kind": "parent_child" if dst == child_id else "child_parent",
                        "delta_aff": 0.0,
                        "delta_trust": 0.0,
                        "summary": "parent-child bond formed at birth",
                    }],
                ))

        return Event(
            year=year,
            category="family",
            title="Child born",
            description=f"{prot.name} and partner welcome {child.name}.",
            involved=[child_id] + ([partner_id] if partner_id else []) + [prot.id],
            actor_id=prot.id,
            tags=["family", "child", "birth"],
            ripple_horizon=3, origin="agent:family",
        )

    # ------------------------------------------------------------------
    # 3. NPC mortality + inheritance
    # ------------------------------------------------------------------

    def _tick_npc_mortality(
        self,
        world: WorldState,
        year: int,
        rng: random.Random,
    ) -> list[Event]:
        """Run a per-NPC mortality check across the protagonist's salient
        ties, bounded by ``_MAX_NPC_PER_TICK``. Emits a Death event per
        deceased NPC; for parents, also routes an inheritance bump.
        """
        events: list[Event] = []
        prot = world.protagonist()
        candidates = _salient_npcs(world, max_n=_MAX_NPC_PER_TICK)
        for npc in candidates:
            if npc.death_year is not None:
                continue
            age = year - npc.birth_year
            if age < 0:
                continue
            p_death = mortality_probability(age, npc.health, wealth_proxy=0.5)
            if rng.random() >= p_death and age <= 105:
                continue
            cause = resolve_cause(npc.health, age)
            npc.death_year = year
            tags = ["death", "loss"]
            inheritance_applied = False
            parent_known = (_is_parent_of(npc.id, prot.id) if world.schema_version < 2
                            else npc.id in FamilyTree.from_graph(
                                world.graph, character_ids=world.characters).parents.get(prot.id, set()))
            if parent_known:
                tags.append("parent_death")
                if world.schema_version < 2:
                    # Historical compatibility only, never a current estate transfer.
                    cur = float(prot.values_alignment.get("wealth_proxy", 0.5))
                    prot.values_alignment["wealth_proxy"] = min(1.0, cur + _INHERITANCE_WEALTH_BUMP)
                    inheritance_applied = True
            if inheritance_applied:
                tags.append("inheritance")
            events.append(Event(
                year=year,
                category="family",
                title=f"Death of {npc.name}",
                description=(
                    f"{npc.name} dies at {age} ({cause})."
                    + (" A small inheritance follows." if inheritance_applied else "")
                ),
                involved=[npc.id],
                tags=tags,
                ripple_horizon=4, origin="agent:family",
            ))
        return events


# ----------------------------------------------------------------------
# Module-level helpers (kept here so FamilyAgent stays self-contained)
# ----------------------------------------------------------------------


def _one_line_backstory(npc_id: str, rng: random.Random) -> str:
    """Length-capped procedural backstory used to seed Character.goals[0].

    Shared shape with SocialAgent so peers, partners, and children all
    carry one rendered backstory at spawn — surfaced in narrative weaver
    + UI without each consumer recomputing prose.
    """
    raw = backstory(npc_id, rng=rng, depth=_BACKSTORY_DEPTH)
    if len(raw) <= _BACKSTORY_MAX_CHARS:
        return raw
    return raw[: _BACKSTORY_MAX_CHARS - 1].rstrip() + "."


def _family_orientation(traits: TraitVector) -> float:
    """Map (agreeableness + traditionalism) / 2 from [-2, 2] into [0, 1].

    Spec calls for this exact proxy. We clamp so a far-extreme outlier
    can't push the probability out of band.
    """
    raw = (traits.agreeableness + traits.traditionalism) / 2.0  # in [-2, 2]
    # Linear map [-2, 2] → [0, 1].
    scaled = (raw + 2.0) / 4.0
    return max(0.0, min(1.0, scaled))


def _blend_traits(a: TraitVector, b: TraitVector, rng: random.Random) -> TraitVector:
    """Seeded-RNG heritability blend.

    The midpoint + mutation math uses the caller-supplied RNG, preserving
    historical arithmetic and reproductive outcomes under the same seed.
    """
    mutation = 0.12
    blended: dict[str, float] = {}
    for field_name in type(a).model_fields:
        av = float(getattr(a, field_name))
        bv = float(getattr(b, field_name))
        mid = (av + bv) / 2.0
        noise = (rng.random() - 0.5) * 2 * mutation
        blended[field_name] = max(-2.0, min(2.0, mid + noise))
    return TraitVector(**blended)


def _is_married(character: Character, world: WorldState | None = None) -> bool:
    from aetherweave.simulation.personal_contracts import is_married
    return is_married(character,world)


def _current_partner_id(world: WorldState) -> str | None:
    """Find the protagonist's current romantic partner id by scanning
    outgoing edges for a romantic_start without a romantic_end.

    Returns the partner id or None.
    """
    pid = world.protagonist_id
    from aetherweave.simulation.personal_contracts import partner_id
    if active_journey(world):
        return partner_id(world,pid)
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    for (a, b), rel in world.graph.edges.items():
        if a != pid or excludes_romance(world.graph, tree, a, b):
            continue
        kinds = [str(h.get("kind", "")) for h in rel.history]
        if "romantic_start" in kinds and "romantic_end" not in kinds:
            if world.schema_version >= 2:
                partner = world.characters.get(b)
                if partner is None or partner.death_year is not None:
                    continue
            return b
    return None


def known_union_partners(world: WorldState, person_id: str) -> set[str]:
    """Graph-proven unions, including legacy known marriages.

    A death/end marker must never turn an identified partner into an anonymous
    spouse. Keep historical marriage edges conservative until divorce/remarriage
    has its own authoritative transition.
    """
    from aetherweave.simulation.personal_contracts import partner_id
    current = partner_id(world,person_id)
    partners: set[str] = {current} if current else set()
    for (a, b), edge in world.graph.edges.items():
        if person_id not in (a, b):
            continue
        other = b if a == person_id else a
        if other == person_id or other not in world.characters:
            continue
        kinds = [str(entry.get("kind", "")) for entry in edge.history]
        if "marriage" in kinds:
            partners.add(other)
        elif world.schema_version >= 2:
            # Dating and organic deepened romance are also existing unions.
            # Use the latest marker so a recorded ending genuinely closes
            # eligibility; do not let NPC background or social auto-seeding
            # create a competing, anonymous relationship.
            markers=[k for k in kinds if k in {"dating","romance","romantic_start",
                     "dating_end","romantic_end","breakup","divorce"}]
            if (markers and markers[-1] in {"dating","romance","romantic_start"}
                    and world.characters[other].death_year is None):
                partners.add(other)
        elif "romantic_start" in kinds and "romantic_end" not in kinds:
            partners.add(other)
    return partners


def _romantic_start_year(edge: Relationship) -> int | None:
    for entry in edge.history:
        if entry.get("kind") == "romantic_start":
            return int(entry.get("year", 0))
    return None


def _children_of(world: WorldState, parent_id: str) -> list[Character]:
    """All Characters with a 'parent_child' edge whose source is parent_id."""
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    return [world.characters[cid] for cid in tree.children_of(parent_id)
            if cid in world.characters and world.characters[cid].death_year is None]


def _is_parent_of(candidate_id: str, child_id: str) -> bool:
    """True when ``candidate_id`` follows the engine's seeded-family id
    convention: ``mother_of_<child>`` or ``father_of_<child>``.

    We avoid scanning the graph here because parent edges in the seeded
    social circle predate this agent and don't carry parent_child
    history markers — the ID convention is the most reliable signal.
    """
    return candidate_id in (f"father_of_{child_id}", f"mother_of_{child_id}")


def _salient_npcs(world: WorldState, *, max_n: int) -> list[Character]:
    """Top-N non-protagonist characters by edge salience to the protagonist.

    Stable ordering: salience desc, then character id asc, so reruns
    produce the same NPC list for the same world.
    """
    pid = world.protagonist_id
    salience_by_id: dict[str, float] = {}
    for (a, b), rel in world.graph.edges.items():
        if rel.salience <= _NPC_SALIENCE_FLOOR:
            continue
        if a == pid:
            other = b
        elif b == pid:
            other = a
        else:
            continue
        prev = salience_by_id.get(other, 0.0)
        # Keep the strongest salience touching this NPC.
        salience_by_id[other] = max(prev, float(rel.salience))
    ranked = sorted(
        salience_by_id.items(),
        key=lambda kv: (-kv[1], kv[0]),
    )
    out: list[Character] = []
    for cid, _sal in ranked[:max_n]:
        char = world.characters.get(cid)
        if char is None or char.is_protagonist:
            continue
        out.append(char)
    from aetherweave.simulation.participant_budget import include_tracked_participant
    return include_journey_participant(world, include_tracked_participant(world, out, max_n), max_n)


__all__ = ["FamilyAgent"]
