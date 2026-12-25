"""CopingCascadeAgent — the downstream cost of a mental break.

StressAgent already accrues CK3-style trait-congruence stress and, when
it crosses 0.8 for three straight years, forces a *coping trait*
(drunkard / isolated / workaholic) onto the protagonist. SubstanceAgent
then turns some of those into addictions. But until this agent, the
coping traits were nearly cosmetic: nothing made carrying them *cost*
anything beyond the substance lane. This agent closes that loop so
"optimizing has a price" becomes real gameplay — the protagonist who is
pushed into a chronic high-stress climb breaks, acquires a coping trait,
and that trait silently bleeds money, frays relationships, and keeps
stress elevated for the rest of life unless they do the work to recover.

The three psychological coping traits and their per-year tolls
--------------------------------------------------------------
  drunkard    — liquid_savings bleeds (~2.5%/yr: the tab, the lost
                opportunities). Plus a stress bump (living with it).
                Bleed is skipped while incarcerated (no bar tab in prison;
                also keeps the frozen-assets invariant honest).
  isolated    — the protagonist's salient ties decay: affection drops,
                salience fades (withdrawal). Plus the largest mental cost
                because isolation feeds on itself. Stress bump.
  workaholic  — the CLASSIC tradeoff: annual_income ticks UP (~1.5%/yr:
                they out-work everyone) while their closest ties lose
                affection (neglect). Stress bump. They end life richer
                and lonelier — the corner office that cost everyone else.

Health cost is deliberately NOT applied as a direct vitality mutation.
Instead each active coping trait adds a small stress bump, and the
existing biology tick already converts stress_load into a mental_stability
decline (``mental_stability -= stress_load * 1.8``). So the health toll
flows through the established pipeline rather than a new bespoke mutation
— provenance stays clean and there's no double-accounting.

Recovery (the phoenix path)
---------------------------
A coping trait is not a life sentence. In any year where the protagonist
is (a) in active therapy, (b) below the stress ceiling, and (c) above the
mental-stability floor, a deterministic roll can shed ONE coping trait —
recording it on ``Character.shed_coping_traits`` and emitting a
provenance event. This makes the full arc legible: break → cost →
recovery.

Provenance discipline
---------------------
- Silent per-year drifts (finance bleed, relationship decay, income gain,
  stress bump) follow the same owning-domain-mutation convention every
  other agent uses (FinancesAgent mutates finances, RelationshipGraph.tick
  mutates edges, StressAgent mutates stress_load). The agent's name IS the
  provenance for those drifts.
- NOTABLE transitions emit a real Event:
    * a salient tie crossing from non-negative into estrangement
      (affection < 0) for the first time under withdrawal/neglect →
      "Drifted apart from X" (social)
    * shedding a coping trait → "Found their way back" (health)

Determinism: the only random draw is the recovery roll, taken through
``rng_factory("stress")`` (shares StressAgent's category — they're the
same subsystem) so a replay at the same seed recovers in the same year.
Every other step is a pure function of world state.

Order: must run AFTER StressAgent (so the break + coping trait exist) and
AFTER TherapyAgent (so this year's therapy event is visible for the
recovery gate), and BEFORE EmotionAgent (so the stress bump is reflected
in the stress→emotion coupling) and BEFORE CoherenceAgent (SSOT
projection). Wired in engine.default_agents accordingly.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import money
from aetherweave.simulation.annual_movements import mark
from aetherweave.models import Event, Relationship, WorldState

# The psychological coping traits this agent governs. Deliberately a
# closed set: crime's ``in_prison:<n>`` markers and any authored flavor
# coping traits (e.g. "hardened", "haunted") are NOT costed here — only
# the StressAgent mental-break outputs.
_PSYCH_COPING: frozenset[str] = frozenset({"drunkard", "isolated", "workaholic"})

# Prison marker prefix — excluded from the psych set defensively even
# though it isn't in _PSYCH_COPING (belt + suspenders).
_PRISON_PREFIX: str = "in_prison:"

# ---- drunkard ----
_DRUNKARD_SAVINGS_BLEED: float = 0.025   # -2.5%/yr liquid savings
_DRUNKARD_STRESS_BUMP: float = 0.015

# ---- isolated ----
_ISOLATED_AFFECTION_DECAY: float = 4.0   # absolute affection drop per salient tie
_ISOLATED_SALIENCE_DECAY: float = 0.12
_ISOLATED_STRESS_BUMP: float = 0.025

# ---- workaholic ----
_WORKAHOLIC_AFFECTION_DECAY: float = 3.0
# The tradeoff: a workaholic banks extra realized earnings each year.
# We add a fraction of annual_income to liquid_savings (a persistent
# STOCK that compounds) rather than bumping annual_income (a FLOW that
# FinancesAgent recomputes from Mincer next tick and would overwrite).
# So the workaholic genuinely ends life richer — the savings persist.
_WORKAHOLIC_SAVINGS_BONUS: float = 0.05   # +5% of annual income banked/yr
_WORKAHOLIC_STRESS_BUMP: float = 0.02

# How many of the protagonist's most-salient ties each social coping
# trait touches per year. Bounded so a huge graph doesn't make the cost
# scale unrealistically — withdrawal hits the people closest to you.
_AFFECTED_TIES: int = 5

# A salient tie is one whose salience clears this floor — same threshold
# the family/career/npc agents use.
_SALIENCE_FLOOR: float = 1.0

# Recovery gate. The ceiling is set to OVERLAP TherapyAgent's firing band
# (therapy fires at stress > 0.5): recovery models "in active treatment
# and stabilizing, not in freefall," so the window is (therapy-active AND
# stress <= 0.65 AND mental >= 55). A protagonist drowning in several
# coping traits keeps stress above the ceiling and recovers harder — which
# is the intended difficulty curve, not a bug. The per-year roll means
# sustained therapy compounds the odds across many years.
_RECOVERY_STRESS_CEIL: float = 0.65
_RECOVERY_MENTAL_FLOOR: float = 55.0
_RECOVERY_PROB: float = 0.30


def _psych_coping(prot) -> list[str]:
    """Distinct psychological coping traits currently carried, in stable
    first-seen order. Excludes prison markers + authored flavor traits."""
    out: list[str] = []
    seen: set[str] = set()
    for trait in prot.coping_traits:
        if trait.startswith(_PRISON_PREFIX):
            continue
        if trait not in _PSYCH_COPING:
            continue
        if trait in seen:
            continue
        seen.add(trait)
        out.append(trait)
    return out


def _salient_out_edges(world: WorldState):
    """The protagonist's outgoing edges to living characters, sorted by
    salience desc then to_id asc (stable). Used to pick whose affection
    withdrawal/neglect erodes."""
    pid = world.protagonist_id
    rows: list[tuple[str, Relationship]] = []
    for (a, b), rel in world.graph.edges.items():
        if a != pid:
            continue
        if rel.salience < _SALIENCE_FLOOR:
            continue
        other = world.characters.get(b)
        if other is None or other.death_year is not None:
            continue
        rows.append((b, rel))
    rows.sort(key=lambda kv: (-kv[1].salience, kv[0]))
    return rows[:_AFFECTED_TIES]


class CopingCascadeAgent(AgentBase):
    """Applies the downstream cost of psychological coping traits, plus a
    deterministic recovery path. See module docstring for the contract.
    """

    name = "coping_cascade"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        traits = _psych_coping(prot)
        if not traits:
            return []

        ctx = getattr(world, "_life_context", None)
        incarcerated = ctx is not None and ctx.status == "incarcerated"

        events: list[Event] = []
        stress_bump = 0.0

        # ---- per-trait silent costs --------------------------------
        if "drunkard" in traits:
            stress_bump += _DRUNKARD_STRESS_BUMP
            if not incarcerated:
                fin = prot.finances
                # Bleed only positive savings — a drunkard in debt doesn't
                # bleed further here (debt accrual is FinancesAgent's lane).
                if fin.liquid_savings > 0.0:
                    if money.historical_replay():
                        fin.liquid_savings = fin.liquid_savings * (1.0 - _DRUNKARD_SAVINGS_BLEED)
                    else:
                        pos = len(fin._money_journal)
                        fin.post("liquid_savings", debit=money.ratio(fin.cents("liquid_savings"), _DRUNKARD_SAVINGS_BLEED))
                        mark(world, fin, pos, "coping_cost")

        if "isolated" in traits:
            stress_bump += _ISOLATED_STRESS_BUMP
            events.extend(self._erode_ties(
                world, year,
                affection_decay=_ISOLATED_AFFECTION_DECAY,
                salience_decay=_ISOLATED_SALIENCE_DECAY,
                cause="isolation",
            ))

        if "workaholic" in traits:
            stress_bump += _WORKAHOLIC_STRESS_BUMP
            # The tradeoff: works harder, banks more — but only while
            # employed AND free (you can't out-earn at the office from a
            # prison cell; the incarceration gate also keeps the
            # no-passive-growth invariant honest, since CoherenceAgent
            # clears the occupation/income only LATER this tick). Add to
            # the liquid_savings STOCK so the gain persists + compounds
            # (FinancesAgent grows the stock; it does not overwrite it).
            if (
                not incarcerated
                and prot.career.current_occupation is not None
                and prot.finances.annual_income > 0.0
            ):
                if money.historical_replay():
                    prot.finances.liquid_savings = (
                        prot.finances.liquid_savings
                        + prot.finances.annual_income * _WORKAHOLIC_SAVINGS_BONUS
                    )
                else:
                    pos = len(prot.finances._money_journal)
                    prot.finances.post("liquid_savings", credit=money.ratio(prot.finances.cents("annual_income"), _WORKAHOLIC_SAVINGS_BONUS))
                    mark(world, prot.finances, pos, "extra_work_savings")
            events.extend(self._erode_ties(
                world, year,
                affection_decay=_WORKAHOLIC_AFFECTION_DECAY,
                salience_decay=0.0,  # neglect dims warmth but you still see them at work
                cause="work",
            ))

        # ---- baseline "living with it" stress bump -----------------
        # Apply the accumulated bump. Clamped to the field bound. This
        # keeps stress elevated so recovery requires genuine effort, but
        # the bump is small enough that a few good years + therapy still
        # win — no unrecoverable death spiral.
        if stress_bump > 0.0:
            prot.health.stress_load = max(0.0, min(1.0, prot.health.stress_load + stress_bump))

        # ---- recovery (phoenix path) -------------------------------
        recovery_event = self._maybe_recover(world, year, traits, rng_factory)
        if recovery_event is not None:
            events.append(recovery_event)

        return events

    # ------------------------------------------------------------------
    # Relationship erosion
    # ------------------------------------------------------------------

    @staticmethod
    def _erode_ties(
        world: WorldState,
        year: int,
        *,
        affection_decay: float,
        salience_decay: float,
        cause: str,
    ) -> list[Event]:
        """Drop affection (and optionally salience) on the protagonist's
        salient ties. Emit a one-shot "Drifted apart" event the first time
        a tie crosses from non-negative affection into estrangement
        (< 0) — that's the narratively meaningful transition, not the
        yearly erosion itself.
        """
        prot = world.protagonist()
        events: list[Event] = []
        for other_id, rel in _salient_out_edges(world):
            was_nonneg = rel.affection >= 0.0
            rel.affection = max(-100.0, rel.affection - affection_decay)
            if salience_decay > 0.0:
                rel.salience = max(0.0, rel.salience - salience_decay)
            now_estranged = rel.affection < 0.0
            if was_nonneg and now_estranged:
                other = world.characters.get(other_id)
                other_name = other.name if other is not None else "someone close"
                events.append(Event(
                    year=year,
                    category="social",
                    title=f"Drifted apart from {other_name.split(' ', 1)[0]}",
                    description=(
                        f"{prot.name}'s {cause} pulled them away; the bond "
                        f"with {other_name} slipped into the cold."
                    ),
                    involved=[other_id],
                    tags=["social", "estrangement", "coping_cost", cause],
                    ripple_horizon=2,
                    origin="agent:coping_cascade",
                ))
        return events

    # ------------------------------------------------------------------
    # Recovery
    # ------------------------------------------------------------------

    def _maybe_recover(
        self,
        world: WorldState,
        year: int,
        traits: list[str],
        rng_factory: RngFactory,
    ) -> Event | None:
        """Shed one coping trait when the protagonist is healing: in
        therapy this year, below the stress ceiling, above the mental
        floor. Deterministic roll keyed to the stress stream so a replay
        recovers in the same year.
        """
        prot = world.protagonist()
        if prot.health.stress_load > _RECOVERY_STRESS_CEIL:
            return None
        if prot.health.mental_stability < _RECOVERY_MENTAL_FLOOR:
            return None
        therapy_this_year = any(
            ev.year == year and "therapy" in ev.tags
            for ev in world.event_log
        )
        if not therapy_this_year:
            return None
        rng = rng_factory("stress")
        if rng.random() >= _RECOVERY_PROB:
            return None

        # Shed the first-carried psych coping trait (stable choice). Remove
        # ONE instance from coping_traits; record it on shed_coping_traits.
        shed = traits[0]
        remaining = list(prot.coping_traits)
        remaining.remove(shed)
        prot.coping_traits = remaining
        prot.shed_coping_traits = [*prot.shed_coping_traits, shed]
        return Event(
            year=year,
            category="health",
            title="Found their way back",
            description=(
                f"After steady work, {prot.name} sheds the '{shed}' that "
                f"the hard years left behind."
            ),
            tags=["recovery", "coping", "phoenix", shed],
            ripple_horizon=3,
            impacts={"mental_stability": 4.0, "stress_load": -0.05},
            origin="agent:coping_cascade",
        )


__all__ = ["CopingCascadeAgent"]
