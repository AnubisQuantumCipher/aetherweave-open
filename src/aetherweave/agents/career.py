"""CareerAgent — life-stage-aware career slice of the per-year tick.

Extracted from the engine and deepened with:
  - Six life stages (child / education / transition / career / retirement
    transition / retired).
  - Trait-driven sector assignment on first hire.
  - Promo / fire / pivot outcomes derived from the same pure performance
    rule the engine used, but emitted as proper Events (category='career')
    that flow through apply_event_impacts the same way curator events do.

Pure data flow: read world, return events; the engine layer mutates
career.history and applies impacts uniformly. Determinism contract:
every random draw goes through ``rng_factory("career")``.
"""
from __future__ import annotations

import random

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Character, Event, WorldState
from aetherweave.models.career import CareerEvent, Occupation
from aetherweave.simulation.rules import compute_performance_and_outcome
from aetherweave.utils.rng import make_rng

# Life-stage age boundaries. Inclusive lower / exclusive upper where it
# matters; comments clarify the intent next to each branch in tick().
_AGE_EDUCATION_START = 6
_AGE_TRANSITION_START = 18
_AGE_CAREER_START = 23
_AGE_RETIREMENT_TRANSITION = 61
_AGE_FULLY_RETIRED = 73

# NPC autonomy: how many salient adult NPCs to tick per year. We keep
# this cheap — a single performance roll, no hire/fire/promo events
# for NPCs (would flood the log; not the protagonist's story).
_MAX_NPC_CAREER_TICKS = 20
_NPC_SALIENCE_FLOOR = 1.0
_NPC_ADULT_AGE_MIN = 18
_NPC_ADULT_AGE_MAX = 65


# Sector affinity: each trait pushes toward (or away from) sectors. The
# weighting is intentionally modest so traits bias rather than dictate
# — two adjacent runs with similar traits can still land in different
# sectors, which is the realism we want.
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

# Plausible entry-level titles per sector. Picked deterministically from
# the year-scoped rng so reruns reproduce.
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

# Initial income (annual, normalized arbitrary units) and prestige seeds
# per sector. Numbers are coarse on purpose — they're a within-game
# economy, not real-world dollars.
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


class CareerAgent(AgentBase):
    """Owns the career slice for the protagonist across the full life arc.

    When registered on the Director, engine.core_rules_tick detects the
    registration and skips its inline career block so this agent's
    rules are authoritative.
    """

    name = "career"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        age = year - prot.birth_year
        rng = rng_factory("career")

        # NPC autonomy: silent performance tick for salient adult NPCs.
        # Runs first so it can't be skipped by the protagonist's early
        # returns below (children/retirees). NPC ticks emit no events
        # — they just drift performance/human_capital realistically.
        self._tick_npc_careers(world, year)
        if world.schema_version >= 2:
            from aetherweave.simulation.life_context import derive_life_context
            if derive_life_context(world).status in {"incarcerated", "hospitalized", "deceased"}:
                return []

        # Child stage (0-5): nothing to do. The world owns this slice.
        if age < _AGE_EDUCATION_START:
            return []

        # Education stage (6-17): grow human capital + a tiny
        # conscientiousness nudge from sustained schoolwork.
        if age < _AGE_TRANSITION_START:
            self._education_tick(world, rng)
            return []

        # Transition stage (18-22): if no job yet, take an entry-level
        # role. If already employed (e.g., started early), still run a
        # mild performance tick.
        if age < _AGE_CAREER_START:
            if prot.career.current_occupation is None:
                return [self._assign_entry_level(world, year, rng)]
            return self._career_year(world, year, rng)

        # Career stage (23-60): full performance + promo/fire/pivot.
        if age < _AGE_RETIREMENT_TRANSITION:
            # A late entrant (e.g., long education) still needs a first job.
            if prot.career.current_occupation is None:
                return [self._assign_entry_level(world, year, rng)]
            return self._career_year(world, year, rng)

        # Retirement transition (61-72): income tapers, prestige holds,
        # performance still ticks but promo gates are tighter.
        if age < _AGE_FULLY_RETIRED:
            return self._retirement_transition(world, year, rng)

        # Fully retired (73+): no more career events; clear the post
        # if still held to mark the boundary.
        if prot.career.current_occupation is not None:
            return [self._retire_event(world, year)]
        return []

    # ------------------------------------------------------------------
    # Stage handlers
    # ------------------------------------------------------------------

    @staticmethod
    def _education_tick(world: WorldState, rng: random.Random) -> None:
        """Human capital grows during school years; conscientiousness gets
        a slow positive drift from sustained homework + structure.
        """
        prot = world.protagonist()
        # ~+1.4 hc/yr with mild noise; capped by model bound (120).
        gain = 1.4 + (rng.random() - 0.5) * 0.4
        prot.career.human_capital = max(
            0.0, min(120.0, prot.career.human_capital + gain)
        )
        # Very small conscientiousness drift — schooling shapes habits.
        prot.traits.conscientiousness = max(
            -2.0, min(2.0, prot.traits.conscientiousness + 0.01)
        )

    def _assign_entry_level(self, world: WorldState, year: int, rng: random.Random) -> Event:
        """Pick a sector by trait affinity, assign an entry-level role,
        append a CareerEvent('hire'), and return an Event(category='career', origin="agent:career").
        """
        prot = world.protagonist()
        sector = self._choose_sector(prot.traits, rng)
        title = rng.choice(list(_SECTOR_ENTRY_TITLES[sector]))
        income, prestige = _SECTOR_BASELINE[sector]
        # Modest jitter so two identical-trait runs don't share income exactly.
        income = round(income * (0.9 + rng.random() * 0.2), 2)
        prestige = round(max(0.0, min(1.0, prestige + (rng.random() - 0.5) * 0.08)), 3)

        prot.career.current_occupation = Occupation(
            title=title,
            sector=sector,  # type: ignore[arg-type]
            income=income,
            income_unit="thousands",
            prestige=prestige,
        )
        prot.career.history.append(CareerEvent(
            year=year,
            kind="hire",
            title=title,
            delta_wealth=income,
            notes=f"entry-level into {sector}",
        ))

        return Event(
            year=year,
            category="career",
            title=f"Hired: {title}",
            description=f"{prot.name} starts as a {title} in {sector}.",
            impacts={"performance_score": 0.05},
            actor_id=prot.id,
            tags=["hire", "career", sector], origin="agent:career",
        )

    def _career_year(self, world: WorldState, year: int, rng: random.Random) -> list[Event]:
        """Run a full performance tick + branch into promo / fire / pivot
        / flat. Always emits exactly one Event so career-event counts in
        the harness stay legible.
        """
        prot = world.protagonist()
        occ = prot.career.current_occupation
        assert occ is not None  # callers guard this

        skill_match = 0.5 + (prot.traits.conscientiousness * 0.12) + (prot.career.human_capital / 240.0)
        discipline = 0.5 + (prot.traits.conscientiousness * 0.12) - (max(0.0, prot.traits.neuroticism) * 0.05)
        # Network proxy from salient relationships — same filter the
        # engine uses for support, kept local to avoid an import cycle.
        network = _network_proxy(world)

        perf, outcome = compute_performance_and_outcome(
            prot.career, world.world_econ_mood, skill_match, discipline, network, rng
        )
        prot.career.performance_score = perf

        # Trait-driven pivot probability. Openness fuels curiosity to
        # leap; neuroticism fuels volatility ("can't sit still");
        # conscientiousness anchors against it. The old 3% fixed gate
        # meant a Stormy Genius (high O, high N, low C) pivoted as
        # rarely as a stable mid-life accountant — the autonomy layer
        # never delivered the personality. With the trait band [-2, 2]:
        #
        #   base 0.02 + openness*0.03 + neuroticism*0.02 - C*0.03
        #
        # For Iris (O=1.0, N=0.95, C=0.39) → ~5.7%/yr ≈ 2-3 pivots in a
        # 50-year career. For a stable type (O=0, N=0, C=1.5) → 0%/yr.
        # For a peak storm (O=2, N=2, C=0) → ~12%/yr.
        pivot_rate = (
            0.02
            + max(0.0, prot.traits.openness) * 0.03
            + max(0.0, prot.traits.neuroticism) * 0.02
            - max(0.0, prot.traits.conscientiousness) * 0.03
        )
        if (
            outcome != "underperforming"
            and prot.traits.openness > 0.3
            and rng.random() < max(0.0, pivot_rate)
        ):
            return [self._pivot(world, year, rng)]

        if outcome == "promo_streak":
            return [self._promo(world, year, rng, occ)]
        if outcome == "underperforming":
            # Fire is not automatic on a single bad year — discipline
            # buffers it. A second roll gates the actual firing.
            if rng.random() < 0.35 - max(0.0, prot.traits.conscientiousness) * 0.10:
                return [self._fire(world, year, occ)]
            return [self._flat(world, year, occ, note="rough year, kept the job")]
        return [self._flat(world, year, occ)]

    def _retirement_transition(self, world: WorldState, year: int, rng: random.Random) -> list[Event]:
        """Income tapers ~12%/yr; prestige holds; performance still rolls
        but promo gates are tighter (effectively no promos here).
        """
        prot = world.protagonist()
        occ = prot.career.current_occupation
        if occ is None:
            return []
        prot.career.reprice_wage(round(occ.income * 0.88, 2))
        prot.career.current_occupation = occ
        # Still tick performance so a late firing can still happen,
        # but promo is gated out by the underperforming branch.
        skill_match = 0.55 + (prot.traits.conscientiousness * 0.10)
        discipline = 0.55 + (prot.traits.conscientiousness * 0.10)
        network = _network_proxy(world)
        perf, outcome = compute_performance_and_outcome(
            prot.career, world.world_econ_mood, skill_match, discipline, network, rng
        )
        prot.career.performance_score = perf
        if outcome == "underperforming" and rng.random() < 0.10:
            return [self._fire(world, year, occ)]
        return [self._flat(world, year, occ, note="winding down")]

    # ------------------------------------------------------------------
    # Outcome emitters — each appends to career.history and returns an Event.
    # ------------------------------------------------------------------

    @staticmethod
    def _promo(world: WorldState, year: int, rng: random.Random, occ: Occupation) -> Event:
        prot = world.protagonist()
        raise_pct = 0.08 + rng.random() * 0.10
        # The ordinary career ladder is bounded; already-earned or
        # explicitly authored high pay is never reduced by this rule.
        base = _SECTOR_BASELINE.get(occ.sector, (30.0, 0.0))[0]
        cap = base * (3000.0 if prot.career.effective_income_unit() == "usd" else 3.0)
        before = occ.income
        prot.career.reprice_wage(round(min(before * (1.0 + raise_pct), max(before, cap)), 2))
        raise_pct = (occ.income-before)/before if before > 0 else 0.0
        occ.prestige = round(min(1.0, occ.prestige + 0.05 + rng.random() * 0.05), 3)
        prot.career.current_occupation = occ
        prot.career.history.append(CareerEvent(
            year=year,
            kind="promo",
            title=occ.title,
            delta_wealth=occ.income * raise_pct,
            delta_reputation=0.05,
            notes="solid performance",
        ))
        return Event(
            year=year,
            category="career",
            title=f"Promoted in {occ.sector}",
            description=f"{prot.name} earns a promotion ({raise_pct * 100:.0f}% raise).",
            impacts={"performance_score": 0.04},
            actor_id=prot.id,
            tags=["promo", "career", occ.sector], origin="agent:career",
        )

    @staticmethod
    def _fire(world: WorldState, year: int, occ: Occupation) -> Event:
        prot = world.protagonist()
        prev_title = occ.title
        prev_sector = occ.sector
        prot.career.current_occupation = None
        # Skills don't disappear, but a fire hurts: small hc tax.
        prot.career.human_capital = max(0.0, prot.career.human_capital - 2.0)
        prot.career.history.append(CareerEvent(
            year=year,
            kind="fire",
            title=prev_title,
            delta_wealth=-occ.income,
            delta_reputation=-0.08,
            notes="performance-related separation",
        ))
        return Event(
            year=year,
            category="career",
            title=f"Let go from {prev_sector}",
            description=f"{prot.name} is let go from the {prev_title} role.",
            impacts={"stress_load": 0.10, "human_capital": -1.5},
            tags=["fire", "career", prev_sector], origin="agent:career",
        )

    def _pivot(self, world: WorldState, year: int, rng: random.Random) -> Event:
        """Change sector — keeps human capital, costs prestige, fresh title."""
        prot = world.protagonist()
        old_sector = (
            prot.career.current_occupation.sector
            if prot.career.current_occupation
            else "none"
        )
        # Pick a new sector excluding the old one.
        candidates = {k: v for k, v in _SECTOR_TRAIT_BIAS.items() if k != old_sector}
        new_sector = self._choose_sector(prot.traits, rng, allowed=candidates)
        title = rng.choice(list(_SECTOR_ENTRY_TITLES[new_sector]))
        income, prestige = _SECTOR_BASELINE[new_sector]
        income = round(income * (0.9 + rng.random() * 0.2), 2)
        # Pivot prestige starts a hair below the sector baseline (you're new).
        prestige = round(max(0.0, prestige - 0.10), 3)
        prot.career.current_occupation = Occupation(
            title=title,
            sector=new_sector,  # type: ignore[arg-type]
            income=income,
            income_unit="thousands",
            prestige=prestige,
        )
        prot.career.history.append(CareerEvent(
            year=year,
            kind="pivot",
            title=title,
            delta_wealth=income,
            notes=f"pivot from {old_sector} to {new_sector}",
        ))
        return Event(
            year=year,
            category="career",
            title=f"Pivoted to {new_sector}",
            description=f"{prot.name} pivots from {old_sector} into {new_sector} as a {title}.",
            impacts={"performance_score": -0.04},
            tags=["pivot", "career", new_sector], origin="agent:career",
        )

    @staticmethod
    def _flat(world: WorldState, year: int, occ: Occupation, note: str = "steady year") -> Event:
        prot = world.protagonist()
        prot.career.history.append(CareerEvent(
            year=year,
            kind="flat",
            title=occ.title,
            notes=note,
        ))
        return Event(
            year=year,
            category="career",
            title=f"Steady year in {occ.sector}",
            description=f"{prot.name} keeps the {occ.title} role; {note}.",
            impacts={},
            tags=["flat", "career", occ.sector], origin="agent:career",
        )

    @staticmethod
    def _retire_event(world: WorldState, year: int) -> Event:
        prot = world.protagonist()
        occ = prot.career.current_occupation
        if occ is None:
            return Event(
                year=year, category="career", title="Retired",
                description=f"{prot.name} settles into full retirement.",
                tags=["retire", "career"], origin="agent:career",
            )
        prot.career.current_occupation = None
        prot.career.history.append(CareerEvent(
            year=year,
            kind="retire",
            title=occ.title,
            notes="full retirement",
        ))
        return Event(
            year=year,
            category="career",
            title="Retired",
            description=f"{prot.name} leaves the {occ.title} role for good.",
            tags=["retire", "career", occ.sector], origin="agent:career",
        )

    # ------------------------------------------------------------------
    # NPC autonomy
    # ------------------------------------------------------------------

    def _tick_npc_careers(self, world: WorldState, year: int) -> None:
        """Silent performance + human_capital drift for salient adult NPCs.

        No events emitted — NPCs don't get hire/fire/promo narration
        (it's not the protagonist's story). Their performance/HC just
        evolves so any system that reads it later sees realistic values.
        """
        for npc in _salient_npcs(world, max_n=_MAX_NPC_CAREER_TICKS):
            if npc.death_year is not None:
                continue
            age = year - npc.birth_year
            if not (_NPC_ADULT_AGE_MIN <= age <= _NPC_ADULT_AGE_MAX):
                continue
            if npc.career.current_occupation is None:
                # NPCs don't auto-hire here; we want a quiet drift, not
                # a parade of job assignments. A small human_capital
                # decay represents unemployment over time.
                npc.career.human_capital = max(
                    10.0, npc.career.human_capital - 0.5
                )
                continue
            npc_rng = make_rng(world.seed, year, "career", extra_salt=npc.id)
            skill = 0.5 + (npc.traits.conscientiousness * 0.1)
            disc = 0.5 + (npc.traits.conscientiousness * 0.1)
            net = 0.4
            perf, _outcome = compute_performance_and_outcome(
                npc.career, world.world_econ_mood, skill, disc, net, npc_rng
            )
            npc.career.performance_score = perf

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _choose_sector(
        traits,  # TraitVector but typed loose to avoid circular import
        rng: random.Random,
        allowed: dict[str, dict[str, float]] | None = None,
    ) -> str:
        """Weighted sector pick. Each sector's weight = 1 + sum(trait * bias).
        Negative weights are floored to a small positive so every sector
        keeps a chance — traits bias, they don't gate.
        """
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


def _salient_npcs(world: WorldState, *, max_n: int) -> list[Character]:
    """Top-N living non-protagonist characters by edge salience.

    Duplicated (intentionally) across agents so they don't import each
    other — agent coupling beyond WorldState is the boundary the
    architecture protects.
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
    from aetherweave.simulation.participant_budget import include_tracked_participant
    return include_tracked_participant(world, out, max_n)


def _network_proxy(world: WorldState) -> float:
    """Coarse network metric: fraction of salient ties scaled by their
    average affection. Used as the 'network' input to the performance
    rule so social investment actually matters at work.
    """
    pid = world.protagonist_id
    affs: list[float] = []
    for (a, b), rel in world.graph.edges.items():
        if rel.salience <= 1.0:
            continue
        if a != pid and b != pid:
            continue
        affs.append(max(0.0, rel.affection) / 100.0)
    if not affs:
        return 0.35  # baseline — even a lonely person has some network
    return max(0.0, min(1.0, 0.35 + 0.65 * (sum(affs) / len(affs))))


__all__ = ["CareerAgent"]
