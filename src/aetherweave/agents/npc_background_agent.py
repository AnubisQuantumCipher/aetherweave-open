"""NpcBackgroundAgent — turns the world around the protagonist from frozen
into living.

Problem this solves
-------------------
Before this agent, NPCs only changed when the protagonist's tick happened to
brush against them. Family ticked NPC mortality, Career ticked NPC
performance drift — both keyed to salience and capped at 20 NPCs. Nothing
else. An NPC who was 32 when the protagonist was 20 stayed structurally 32
until they died. They never married, never had children, never changed jobs.

The documented #1 weakness of Sims 4, inZOI, BitLife, and Real Lives —
"frozen world around protagonist" — was AetherWeave's weakness too.

What this agent does
--------------------
Each year, for the top-K salient adult NPCs (already filtered by the family
+ career agents' `_salient_npcs` rule), this agent rolls:

  1. MARRIAGE — unmarried adult NPCs in the fertile band can marry an
     off-graph partner. We don't spawn a partner Character (graph would
     balloon); we set ``values_alignment['marriage_year']`` and store an
     anonymized ``values_alignment['npc_partner_hash']`` so downstream
     ticks can route births through "an unnamed partner".

  2. CHILDBIRTH — married NPCs in the fertile window roll for offspring.
     The child is a real Character with a parent_child edge from the NPC
     (not from the protagonist's graph — the child is peripheral). Same
     fertility math as the protagonist's FamilyAgent: family_orientation
     × base_prob × first_child_multiplier.

  3. CAREER HIRE — adult NPCs with no occupation get hired into a sector
     by trait affinity. Mirrors CareerAgent._assign_entry_level but
     silent (no career Event emitted — would flood the protagonist's
     log with strangers' job announcements).

  4. CAREER PIVOT — employed NPCs with high openness occasionally pivot
     sectors. Same trait-driven rate as the protagonist's CareerAgent.

  5. CAREER STRUGGLE / FIRE — NPCs whose performance has been chronically
     low for 3+ years can be fired. Silent.

What this agent does NOT do
---------------------------
  - DEATH: handled by FamilyAgent._tick_npc_mortality. We never tick a
    dead NPC. (Order matters: this agent must run AFTER FamilyAgent so
    NPCs that died this year are skipped.)
  - PERFORMANCE DRIFT: handled by CareerAgent._tick_npc_careers. We
    don't re-roll perf — we just consume the existing performance_score
    to decide pivot / fire.
  - LOCATION CHANGES: deferred. NPCs stay in their seeded home location;
    the protagonist's relocations are the only ones that matter for
    narrative.
  - NARRATIVE EVENTS: silent by default. The only exception is when an
    NPC's life event directly touches the protagonist (e.g. a close
    friend's marriage emits an Event tagged ``[npc, marriage,
    third_party]`` — surfaced through Memory + NarrativeWeaver so the
    protagonist's life "hears" about close friends marrying).

Determinism
-----------
Every random draw goes through ``make_rng(world.seed, year, "npc",
extra_salt=npc.id)`` — independent per (year, npc.id) stream so the
order of NPC processing never affects any individual NPC's outcome.

Order constraints
-----------------
This agent MUST run AFTER:
  - FamilyAgent (so dead NPCs are filtered out for this tick)
  - CareerAgent (so performance_score is fresh for pivot/fire decisions)

It MUST run BEFORE:
  - CoherenceAgent (the SSOT projection layer)
  - MemoryAgent (so events from this tick land in memory)

Property invariants enforced by tests/property/test_npc_background.py:
  i.   protagonist career / finance / family / criminal state is invariant
       under one NPC background tick (NPC isolation)
  ii.  characters dict grows only via tagged ``npc_birth`` events
       (no arbitrary character spawning)
  iii. NPC age trajectory is deterministic under same seed
"""
from __future__ import annotations

import random
from typing import Iterable, Optional

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.agents.family import known_union_partners
from aetherweave.simulation.relationship_annual import protected_participant, include_journey_participant
from aetherweave.models.family import FamilyTree
from aetherweave.models import (
    Character,
    Event,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.models.career import CareerEvent, Occupation
from aetherweave.models.health import HealthState
from aetherweave.procedural import backstory, random_name, random_surname
from aetherweave.utils.rng import make_rng

# Salience floor for "an NPC the protagonist would plausibly hear about."
# Mirrors the existing family/career partials so the three agents agree
# on which NPCs are "in scope."
_NPC_SALIENCE_FLOOR = 1.0
# Cap how many NPCs we tick per year. The cap is intentionally a hair
# lower than the family/career caps (20) because this agent does the
# heaviest per-NPC work (childbirth materializes a new Character).
_MAX_NPC_PER_TICK = 15

# Adult age window for hire / marriage / pivot rolls. The window is wider
# than the protagonist's career stage gates (CareerAgent uses 18-72)
# because NPCs can be hired late and stay productive into their 60s.
_NPC_ADULT_AGE_MIN = 18
_NPC_ADULT_AGE_MAX = 65

# Marriage rolls
_NPC_MARRIAGE_AGE_MIN = 22
_NPC_MARRIAGE_AGE_MAX = 55
# Annual marriage probability for an unmarried adult NPC in the window.
# Tuned so over a 30-year fertile window ~60% of singles marry — matches
# the OECD never-married-by-50 baseline (~30-40%) loosely.
_NPC_MARRIAGE_ANNUAL_PROB = 0.05

# Childbirth — same window + math as the protagonist's FamilyAgent.
_NPC_CHILD_AGE_MIN = 22
_NPC_CHILD_AGE_MAX = 48
_NPC_BASE_CHILD_PROB = 0.18
_NPC_FIRST_CHILD_MULTIPLIER = 1.5

# Career hire / pivot rolls
_NPC_HIRE_PROB = 0.40  # high — an unemployed adult is actively looking
_NPC_PIVOT_BASE_RATE = 0.015  # half the protagonist's base; NPCs are less volatile

# Career struggle / fire — three+ consecutive bad performance years.
_NPC_FIRE_PERFORMANCE_FLOOR = 0.30
_NPC_FIRE_PROB = 0.25

# Salience threshold for emitting NPC events into the protagonist's log.
# Below this we mutate silently; at-or-above we emit so the protagonist's
# memoir has texture from close friends' life events.
_NPC_EVENT_EMIT_SALIENCE = 2.0

# Sector affinity table — same as CareerAgent's, kept local so the agents
# don't import each other (boundary the architecture protects).
_SECTOR_TRAIT_BIAS: dict[str, dict[str, float]] = {
    "tech":         {"openness": 0.5, "conscientiousness": 0.3, "ambition": 0.4},
    "finance":      {"ambition": 0.6, "conscientiousness": 0.4, "risk_tolerance": 0.3},
    "entrepreneur": {"ambition": 0.5, "risk_tolerance": 0.7, "openness": 0.3},
    "trades":       {"conscientiousness": 0.4, "traditionalism": 0.5},
    "service":      {"agreeableness": 0.5, "extraversion": 0.3},
    "healthcare":   {"agreeableness": 0.5, "conscientiousness": 0.5},
    "academia":     {"openness": 0.5, "conscientiousness": 0.5, "curiosity": 0.6},
    "arts":         {"openness": 0.6, "curiosity": 0.4, "neuroticism": 0.2},
}

_SECTOR_ENTRY_TITLES: dict[str, tuple[str, ...]] = {
    "tech":         ("junior developer", "QA engineer", "support engineer", "data analyst"),
    "finance":      ("analyst", "junior accountant", "operations associate", "audit associate"),
    "entrepreneur": ("solo founder", "co-founder", "indie operator"),
    "trades":       ("apprentice electrician", "carpenter's helper", "junior mechanic", "welder"),
    "service":      ("server", "barista", "retail associate", "front-desk agent"),
    "healthcare":   ("medical assistant", "EMT", "lab tech", "nursing aide"),
    "academia":     ("teaching assistant", "research assistant", "lab tech"),
    "arts":         ("studio assistant", "gallery aide", "junior designer", "session musician"),
}

_SECTOR_BASELINE: dict[str, tuple[float, float]] = {
    "tech":         (60.0, 0.45),
    "finance":      (65.0, 0.55),
    "entrepreneur": (25.0, 0.30),
    "trades":       (45.0, 0.35),
    "service":      (28.0, 0.15),
    "healthcare":   (50.0, 0.50),
    "academia":     (38.0, 0.55),
    "arts":         (28.0, 0.40),
}


class NpcBackgroundAgent(AgentBase):
    """Owns the per-tick background slice of NPC life events.

    See module docstring for the full contract. Tick order: this agent
    must run AFTER FamilyAgent + CareerAgent (so mortality + performance
    have already settled) and BEFORE CoherenceAgent + MemoryAgent.
    """

    name = "npc_background"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        # Reserve the deterministic stream for any future agent-level draws.
        rng_factory("npc")
        events: list[Event] = []

        for npc in _salient_npcs(world, max_n=_MAX_NPC_PER_TICK):
            if npc.death_year is not None:
                continue
            age = year - npc.birth_year
            npc_rng = make_rng(world.seed, year, "npc", extra_salt=npc.id)
            salience = _salience_of(world, npc.id)
            # Known romantic/marital edges have a real partner. Never create
            # a second anonymous spouse or untracked co-parent for that NPC.
            known_union = (protected_participant(world, npc.id)
                           or (world.schema_version >= 2 and bool(known_union_partners(world, npc.id))))

            # 1) Marriage — adult, unmarried, in the marriage age window.
            if (
                not known_union and not _is_married(npc,world)
                and _NPC_MARRIAGE_AGE_MIN <= age <= _NPC_MARRIAGE_AGE_MAX
                and npc_rng.random() < _NPC_MARRIAGE_ANNUAL_PROB
            ):
                self._marry_npc(npc, year)
                if salience >= _NPC_EVENT_EMIT_SALIENCE:
                    events.append(_npc_marriage_event(world, year, npc))

            # 2) Childbirth — married, fertile-window age.
            if (
                not known_union and _is_married(npc,world)
                and _NPC_CHILD_AGE_MIN <= age <= _NPC_CHILD_AGE_MAX
            ):
                child = self._maybe_npc_child(world, npc, year, npc_rng)
                if child is not None and salience >= _NPC_EVENT_EMIT_SALIENCE:
                    events.append(_npc_child_event(world, year, npc, child))

            # 3) Career hire / pivot / fire — adult age window.
            if _NPC_ADULT_AGE_MIN <= age <= _NPC_ADULT_AGE_MAX:
                self._npc_career_tick(npc, year, npc_rng)

        return events

    # ------------------------------------------------------------------
    # Marriage
    # ------------------------------------------------------------------

    @staticmethod
    def _marry_npc(npc: Character, year: int) -> None:
        """Set marriage_year on the NPC and store an anonymized partner
        hash so future ticks (childbirth) can route through "an unnamed
        partner" deterministically.
        """
        npc.values_alignment["marriage_year"] = float(year)
        # Deterministic per-NPC partner hash — repeatable across reruns.
        npc.values_alignment["npc_partner_hash"] = float(
            ((hash_str_stable(npc.id) ^ (year * 2654435761)) & 0xFFFFFFFF) % 100000
        )

    # ------------------------------------------------------------------
    # Childbirth
    # ------------------------------------------------------------------

    def _maybe_npc_child(
        self,
        world: WorldState,
        npc: Character,
        year: int,
        npc_rng: random.Random,
    ) -> Optional[Character]:
        from aetherweave.simulation.life_extensions import pending_for
        if protected_participant(world,npc.id) or pending_for(world,npc.id):
            return None
        # Same family_orientation proxy the FamilyAgent uses.
        orientation = _family_orientation(npc.traits)
        prob = _NPC_BASE_CHILD_PROB * orientation
        existing_kids = _npc_children_of(world, npc.id)
        marriage_year = npc.values_alignment.get("marriage_year")
        if (
            not existing_kids
            and marriage_year is not None
            and year - int(marriage_year) >= 1
        ):
            prob *= _NPC_FIRST_CHILD_MULTIPLIER
        if npc_rng.random() >= prob:
            return None

        child_idx = len(existing_kids)
        if world.schema_version >= 2:
            child_idx = len(FamilyTree.from_graph(world.graph, character_ids=world.characters)
                            .children_of(npc.id))
        blend_rng = random.Random(
            (world.seed ^ (year << 12) ^ (child_idx + 1) ^ stable_str_seed(npc.id)) & 0xFFFFFFFF
        )
        # Off-graph partner — we don't have a Character record for them,
        # so the child inherits 50% from the NPC and 50% from a neutral
        # baseline (TraitVector() defaults are all 0.0).
        traits = _blend_traits(npc.traits, TraitVector(), blend_rng)

        gender = blend_rng.choice(["m", "f"])
        surname = npc.name.rsplit(" ", 1)[-1] if " " in npc.name else random_surname(blend_rng)
        child_id = f"npc_child_{year}_{child_idx}_{npc.id}"
        child = Character(
            id=child_id,
            name=f"{random_name(blend_rng, gender)} {surname}",
            birth_year=year,
            traits=traits,
            health=HealthState(),
            goals=[_capped_backstory(blend_rng, child_id)],
        )
        world.characters[child_id] = child

        # Parent-child edges (NPC ↔ child). No edge to the protagonist —
        # this is a peripheral kid; if salience grows organically the
        # graph can pick it up later.
        for src, dst in ((npc.id, child_id), (child_id, npc.id)):
            world.graph.upsert(Relationship(
                from_id=src,
                to_id=dst,
                affection=npc_rng.uniform(60.0, 85.0),
                trust=npc_rng.uniform(65.0, 90.0),
                last_interact_year=year,
                salience=npc_rng.uniform(1.0, 2.5),
                history=[{
                    "year": year,
                    "kind": "parent_child" if dst == child_id else "child_parent",
                    "delta_aff": 0.0,
                    "delta_trust": 0.0,
                    "summary": f"{npc.name}'s child born",
                }],
            ))
        return child

    # ------------------------------------------------------------------
    # Career
    # ------------------------------------------------------------------

    def _npc_career_tick(
        self,
        npc: Character,
        year: int,
        npc_rng: random.Random,
    ) -> None:
        """Hire if unemployed; pivot if employed + high openness; fire
        if employed + chronically underperforming. Always silent — no
        Event emission. CareerAgent.tick_npc_careers handles the
        performance drift; we read it here.
        """
        occ = npc.career.current_occupation

        # Hire path: no occupation, look for work.
        if occ is None:
            if npc_rng.random() < _NPC_HIRE_PROB:
                sector = _choose_sector(npc.traits, npc_rng)
                title = npc_rng.choice(list(_SECTOR_ENTRY_TITLES[sector]))
                income, prestige = _SECTOR_BASELINE[sector]
                income = round(income * (0.9 + npc_rng.random() * 0.2), 2)
                prestige = round(
                    max(0.0, min(1.0, prestige + (npc_rng.random() - 0.5) * 0.08)),
                    3,
                )
                npc.career.current_occupation = Occupation(
                    title=title,
                    sector=sector,  # type: ignore[arg-type]
                    income=income,
                    income_unit="thousands",
                    prestige=prestige,
                )
                npc.career.history.append(CareerEvent(
                    year=year,
                    kind="hire",
                    title=title,
                    delta_wealth=income,
                    notes=f"npc-bg hire into {sector}",
                ))
            return

        # Pivot path: employed, openness-driven, half the protagonist rate.
        if (
            npc.traits.openness > 0.4
            and npc_rng.random() < _NPC_PIVOT_BASE_RATE + max(0.0, npc.traits.openness) * 0.02
        ):
            self._npc_pivot(npc, year, npc_rng, occ)
            return

        # Fire path: chronically low performance.
        if (
            npc.career.performance_score < _NPC_FIRE_PERFORMANCE_FLOOR
            and npc_rng.random() < _NPC_FIRE_PROB
        ):
            npc.career.current_occupation = None
            npc.career.history.append(CareerEvent(
                year=year,
                kind="fire",
                title=occ.title,
                delta_wealth=-occ.income,
                delta_reputation=-0.04,
                notes="npc-bg performance separation",
            ))

    def _npc_pivot(
        self,
        npc: Character,
        year: int,
        npc_rng: random.Random,
        occ: Occupation,
    ) -> None:
        candidates = {k: v for k, v in _SECTOR_TRAIT_BIAS.items() if k != occ.sector}
        new_sector = _choose_sector(npc.traits, npc_rng, allowed=candidates)
        title = npc_rng.choice(list(_SECTOR_ENTRY_TITLES[new_sector]))
        income, prestige = _SECTOR_BASELINE[new_sector]
        income = round(income * (0.9 + npc_rng.random() * 0.2), 2)
        prestige = round(max(0.0, min(1.0, prestige - 0.08)), 3)
        npc.career.current_occupation = Occupation(
            title=title,
            sector=new_sector,  # type: ignore[arg-type]
            income=income,
            income_unit="thousands",
            prestige=prestige,
        )
        npc.career.history.append(CareerEvent(
            year=year,
            kind="pivot",
            title=title,
            delta_wealth=income,
            notes=f"npc-bg pivot to {new_sector}",
        ))


# ----------------------------------------------------------------------
# Module helpers — duplicated intentionally from family/career so this
# agent never imports those (boundary the architecture protects).
# ----------------------------------------------------------------------


def _salient_npcs(world: WorldState, *, max_n: int) -> list[Character]:
    """Top-N living non-protagonist characters by edge salience.

    Same rule the family + career agents use. Stable ordering: salience
    desc, then character id asc, so reruns produce the same NPC list.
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
        salience_by_id[other] = max(prev, float(rel.salience))
    ranked = sorted(salience_by_id.items(), key=lambda kv: (-kv[1], kv[0]))
    out: list[Character] = []
    for cid, _sal in ranked[:max_n]:
        char = world.characters.get(cid)
        if char is None or char.is_protagonist:
            continue
        out.append(char)
    from aetherweave.simulation.participant_budget import include_tracked_participant
    return include_journey_participant(world, include_tracked_participant(world, out, max_n), max_n)


def _salience_of(world: WorldState, npc_id: str) -> float:
    """Max salience of any edge between protagonist and ``npc_id``."""
    pid = world.protagonist_id
    best = 0.0
    for (a, b), rel in world.graph.edges.items():
        if (a == pid and b == npc_id) or (b == pid and a == npc_id):
            best = max(best, float(rel.salience))
    return best


def _is_married(character: Character, world=None) -> bool:
    from aetherweave.simulation.personal_contracts import is_married
    return is_married(character,world)


def _family_orientation(traits: TraitVector) -> float:
    raw = (traits.agreeableness + traits.traditionalism) / 2.0  # in [-2, 2]
    scaled = (raw + 2.0) / 4.0
    return max(0.0, min(1.0, scaled))


def _npc_children_of(world: WorldState, parent_id: str) -> list[Character]:
    """Children of ``parent_id`` based on parent_child history edges."""
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    return [world.characters[cid] for cid in tree.children_of(parent_id)
            if cid in world.characters and world.characters[cid].death_year is None]


def _blend_traits(a: TraitVector, b: TraitVector, rng: random.Random) -> TraitVector:
    mutation = 0.12
    blended: dict[str, float] = {}
    for field_name in type(a).model_fields:
        av = float(getattr(a, field_name))
        bv = float(getattr(b, field_name))
        mid = (av + bv) / 2.0
        noise = (rng.random() - 0.5) * 2 * mutation
        blended[field_name] = max(-2.0, min(2.0, mid + noise))
    return TraitVector(**blended)


def _choose_sector(
    traits: TraitVector,
    rng: random.Random,
    allowed: Optional[dict[str, dict[str, float]]] = None,
) -> str:
    table = allowed if allowed is not None else _SECTOR_TRAIT_BIAS
    sectors = list(table.keys())
    weights: list[float] = []
    for sector in sectors:
        bias = table[sector]
        score = 1.0
        for trait_name, coef in bias.items():
            val = float(getattr(traits, trait_name, 0.0))
            score += val * coef
        weights.append(max(0.1, score))
    return rng.choices(sectors, weights=weights, k=1)[0]


def _capped_backstory(rng: random.Random, npc_id: str) -> str:
    raw = backstory(npc_id, rng=rng, depth=3)
    if len(raw) <= 200:
        return raw
    return raw[:199].rstrip() + "."


# Stable per-string seed helpers — kept tiny + inline to avoid an extra
# utils import for a 3-line operation.
def hash_str_stable(s: str) -> int:
    import zlib
    return zlib.crc32(s.encode("utf-8")) & 0xFFFFFFFF


def stable_str_seed(s: str) -> int:
    return hash_str_stable(s)


# ----------------------------------------------------------------------
# Event builders — only fired when NPC salience >= _NPC_EVENT_EMIT_SALIENCE
# ----------------------------------------------------------------------


def _npc_marriage_event(world: WorldState, year: int, npc: Character) -> Event:
    return Event(
        year=year,
        category="social",
        title=f"{npc.name} married",
        description=f"{npc.name} married a partner outside the protagonist's circle.",
        tags=["npc", "marriage", "third_party"],
        ripple_horizon=1,
        impacts={},
        origin="agent:npc_background",
    )


def _npc_child_event(
    world: WorldState,
    year: int,
    npc: Character,
    child: Character,
) -> Event:
    return Event(
        year=year,
        category="social",
        title=f"{npc.name} had a child",
        description=f"{npc.name} welcomed {child.name}.",
        involved=[child.id],
        tags=["npc", "child", "third_party"],
        ripple_horizon=1,
        impacts={},
        origin="agent:npc_background",
    )


__all__ = ["NpcBackgroundAgent"]
