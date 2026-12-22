"""BiologyAgent — health + chronic conditions slice of the per-year tick.

Extracted from the engine's inline biology chunk and deepened with a
logistic-based chronic-condition draw. Pure rules: takes the world,
returns Events, never touches I/O. Determinism contract: every random
draw goes through ``rng_factory("health")``.

When registered on the Director, BiologyAgent OWNS the protagonist's
health tick — engine.core_rules_tick detects the registration and
skips its inline biology block to avoid double-application.
"""
from __future__ import annotations

import math
import random

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Character, Condition, Event, WorldState
from aetherweave.simulation.rules import apply_aging_and_lifestyle
from aetherweave.utils.rng import make_rng

# Catalog of chronic conditions Biology can draw. Each entry pairs a
# canonical name (matched by resolve_cause via substring) with a
# severity sampled from a band. Kept small + honest; data/* could
# later override this without touching the agent.
_CHRONIC_DRAWS: tuple[tuple[str, str, float, float], ...] = (
    ("cardio", "hypertension", 0.15, 0.45),
    ("cardio", "coronary disease", 0.35, 0.75),
    ("metabolic", "type 2 diabetes", 0.25, 0.65),
    ("respiratory", "chronic bronchitis", 0.20, 0.60),
    ("oncology", "early-stage cancer", 0.30, 0.70),
    ("cognitive", "mild cognitive decline", 0.20, 0.55),
    ("autoimmune", "autoimmune flare", 0.20, 0.55),
)

# Logistic risk parameters. Calibrated so under-30 with no stress
# basically never triggers, and 70+ with chronic stress + matching
# genetic risk hits ~0.06-0.10 per year — non-trivial but not a coin flip.
_LOGISTIC_INTERCEPT = -7.5
_AGE_COEF = 0.06
_STRESS_COEF = 2.6
_GENETIC_COEF = 1.8
_EXISTING_PENALTY = 0.45  # each existing chronic raises baseline a bit

# NPC tick budget. Only the top-N most-salient ties to the protagonist
# get a per-year health tick so compute stays bounded across a long life.
_MAX_NPC_HEALTH_TICKS = 20
_NPC_SALIENCE_FLOOR = 1.0


class BiologyAgent(AgentBase):
    """Owns health + chronic-condition emission.

    On tick:
      1. Compute lifestyle from traits + active mood. (Action effects
         are kept in the engine's action block to avoid cross-agent
         coupling on a Phase 2 boundary.)
      2. Compute social support from salient protagonist edges.
      3. Apply aging + lifestyle (pure rule).
      4. Roll a logistic chronic-risk gate; on hit, sample a
         condition, append it, and emit an Event(category='health', origin="agent:biology").
    """

    name = "biology"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        age = year - prot.birth_year
        rng = rng_factory("health")

        lifestyle = self._lifestyle(prot.traits.conscientiousness, prot.traits.neuroticism)
        support = _protagonist_support(world)

        # Apply aging + lifestyle through the same pure rule the engine used.
        prot.health = apply_aging_and_lifestyle(prot.health, age, lifestyle, support, rng)

        events: list[Event] = []
        diagnosis = self._maybe_diagnose_chronic(world, year, age, rng)
        if diagnosis is not None:
            events.append(diagnosis)

        # NPC autonomy: tick health for salient non-protagonist characters
        # so they age realistically alongside the protagonist. Bounded by
        # _MAX_NPC_HEALTH_TICKS. We deliberately do NOT emit diagnosis
        # events for NPCs — it would flood the log; the health tick is
        # enough for mortality (FamilyAgent) to find them realistically.
        self._tick_npc_health(world, year)
        return events

    def _tick_npc_health(self, world: WorldState, year: int) -> None:
        """Apply ``apply_aging_and_lifestyle`` to the top-N salient NPCs.

        Each NPC gets a category-isolated RNG seeded with its character id
        so its health trajectory is reproducible regardless of which other
        NPCs are alive that year.
        """
        for npc in _salient_npcs(world, max_n=_MAX_NPC_HEALTH_TICKS):
            if npc.death_year is not None:
                continue
            age = year - npc.birth_year
            if age < 0:
                continue
            lifestyle = self._lifestyle(
                npc.traits.conscientiousness, npc.traits.neuroticism
            )
            # No graph-derived support for NPCs (we don't model their full
            # ego networks); a neutral 0.4 keeps the curve realistic.
            npc_rng = make_rng(world.seed, year, "health", extra_salt=npc.id)
            npc.health = apply_aging_and_lifestyle(
                npc.health, age, lifestyle, 0.4, npc_rng
            )

    @staticmethod
    def _lifestyle(conscientiousness: float, neuroticism: float) -> float:
        """Map traits to a 0..1 lifestyle score.

        Same baseline + conscientiousness slope as the engine; neuroticism
        bleeds a little quality off (stress-eating / sleep). Result clamped.
        """
        raw = 0.55 + (conscientiousness * 0.08) - (max(0.0, neuroticism) * 0.05)
        return max(0.0, min(1.0, raw))

    def _maybe_diagnose_chronic(
        self,
        world: WorldState,
        year: int,
        age: int,
        rng: random.Random,
    ) -> Event | None:
        """Logistic chronic-condition draw. Returns an Event or None.

        Risk increases with age, stress_load, matching genetic risk, and
        the number of existing chronics (compounding). Under-25 with no
        stress and no genetic flag effectively never fires.
        """
        prot = world.protagonist()
        # Pick a candidate domain first so genetic risk can match — this
        # lets a person with a flagged 'cardio' genetic risk be more
        # likely to develop a cardio condition specifically.
        candidate = self._weighted_candidate(prot.health.genetic_risks, rng)
        domain, condition_name, sev_lo, sev_hi = candidate
        genetic_match = float(prot.health.genetic_risks.get(domain, 0.0))

        logit = (
            _LOGISTIC_INTERCEPT
            + _AGE_COEF * max(0, age - 20)
            + _STRESS_COEF * prot.health.stress_load
            + _GENETIC_COEF * genetic_match
            + _EXISTING_PENALTY * len(prot.health.chronic_conditions)
        )
        prob = 1.0 / (1.0 + math.exp(-logit))

        if rng.random() >= prob:
            return None

        # Suppress duplicate diagnoses — one of each condition is enough;
        # severity can drift via other systems later.
        if any(c.name == condition_name for c in prot.health.chronic_conditions):
            return None

        severity = rng.uniform(sev_lo, sev_hi)
        cond = Condition(
            name=condition_name,
            severity=severity,
            onset_year=year,
            chronic=True,
            treatable=domain not in {"cognitive", "oncology"},
        )
        prot.health.chronic_conditions.append(cond)

        return Event(
            year=year,
            category="health",
            title=f"Diagnosed: {condition_name}",
            description=(
                f"At {age}, after years of accumulated load, "
                f"{prot.name} is diagnosed with {condition_name} "
                f"(severity {severity:.2f})."
            ),
            impacts={"stress_load": 0.06},
            tags=["chronic", "diagnosis", domain], origin="agent:biology",
        )

    @staticmethod
    def _weighted_candidate(
        genetic_risks: dict[str, float],
        rng: random.Random,
    ) -> tuple[str, str, float, float]:
        """Pick a draw from _CHRONIC_DRAWS, weighting domains with elevated
        genetic risk. Default weight 1.0; +genetic_risks[domain] additive.
        """
        weights = [1.0 + 2.0 * max(0.0, genetic_risks.get(domain, 0.0))
                   for (domain, _, _, _) in _CHRONIC_DRAWS]
        return rng.choices(_CHRONIC_DRAWS, weights=weights, k=1)[0]


def _salient_npcs(world: WorldState, *, max_n: int) -> list[Character]:
    """Top-N living non-protagonist characters by edge salience.

    Stable ordering: salience desc, then character id asc. Mirrors the
    FamilyAgent selector — kept here as a private helper rather than
    cross-importing, since agents must not depend on each other.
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
        salience_by_id[other] = max(salience_by_id.get(other, 0.0), float(rel.salience))
    ranked = sorted(salience_by_id.items(), key=lambda kv: (-kv[1], kv[0]))
    out: list[Character] = []
    for cid, _sal in ranked[:max_n]:
        char = world.characters.get(cid)
        if char is None or char.is_protagonist:
            continue
        out.append(char)
    return out


def _protagonist_support(world: WorldState) -> float:
    """Mirror of engine._protagonist_support — extracted here so the agent
    is fully self-contained. Mean of (affection * 0.6 + trust * 0.4) over
    salient edges touching the protagonist. Clamped to [0.0, 1.0].
    """
    pid = world.protagonist_id
    scores: list[float] = []
    for (a, b), rel in world.graph.edges.items():
        if rel.salience <= 1.0:
            continue
        if a != pid and b != pid:
            continue
        aff = max(0.0, rel.affection) / 100.0
        tr = max(0.0, rel.trust) / 100.0
        scores.append(aff * 0.6 + tr * 0.4)
    if not scores:
        return 0.0
    return max(0.0, min(1.0, sum(scores) / len(scores)))


__all__ = ["BiologyAgent"]
