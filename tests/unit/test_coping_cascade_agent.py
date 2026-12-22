"""Unit tests for CopingCascadeAgent — the downstream cost of a break.

Covers each coping trait's per-year toll, the recovery (phoenix) path,
the incarceration finance gate, the prison-marker exclusion, the
estrangement-event transition, and determinism.
"""
from __future__ import annotations

import random

import pytest

from aetherweave.agents.coping_cascade_agent import CopingCascadeAgent, _psych_coping
from aetherweave.models import Character, Relationship, WorldState
from aetherweave.models.career import Occupation
from aetherweave.simulation.life_context import LifeContext


def _rng_factory(ws: WorldState):
    from aetherweave.utils.rng import make_rng
    return lambda cat: make_rng(ws.seed, ws.current_year, cat)  # type: ignore[arg-type]


def _world(
    *,
    seed: int = 1,
    coping: list[str] | None = None,
    savings: float = 100_000.0,
    income: float = 80_000.0,
    employed: bool = True,
    ties: int = 0,
    tie_affection: float = 50.0,
    current_year: int = 2025,
    birth_year: int = 1990,
) -> tuple[WorldState, Character]:
    prot = Character(id="p", name="Pat Vale", birth_year=birth_year, is_protagonist=True)
    prot.coping_traits = coping or []
    prot.finances.liquid_savings = savings
    prot.finances.annual_income = income
    if employed:
        prot.career.current_occupation = Occupation(
            title="dev", sector="tech", income=80.0, prestige=0.5
        )
    ws = WorldState(seed=seed, current_year=current_year, protagonist_id="p", characters={"p": prot})
    for i in range(ties):
        fid = f"friend_{i}"
        # Mutate ws.characters directly — pydantic copies the dict passed
        # to the constructor, so populating a local dict afterward would
        # not reach world state (and the agent correctly skips edges to
        # characters it can't find).
        ws.characters[fid] = Character(id=fid, name=f"Friend{i} Surname", birth_year=birth_year)
        ws.graph.upsert(Relationship(
            from_id="p", to_id=fid, affection=tie_affection, salience=3.0,
        ))
    return ws, prot


# ---------------------------------------------------------------------- #
# Psych-coping filtering                                                  #
# ---------------------------------------------------------------------- #


def test_psych_coping_excludes_prison_and_flavor_traits() -> None:
    prot = Character(id="p", name="P", birth_year=1990)
    prot.coping_traits = ["drunkard", "in_prison:5", "haunted", "workaholic", "drunkard"]
    # Only the psych set, deduped, in first-seen order.
    assert _psych_coping(prot) == ["drunkard", "workaholic"]


def test_no_coping_traits_is_noop() -> None:
    ws, prot = _world(coping=[])
    agent = CopingCascadeAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws))
    assert events == []
    assert prot.finances.liquid_savings == 100_000.0


# ---------------------------------------------------------------------- #
# drunkard — finance bleed                                                #
# ---------------------------------------------------------------------- #


def test_drunkard_bleeds_savings() -> None:
    ws, prot = _world(coping=["drunkard"], savings=100_000.0)
    CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    # -2.5% bleed.
    assert prot.finances.liquid_savings == pytest.approx(97_500.0)


def test_drunkard_does_not_bleed_negative_savings() -> None:
    ws, prot = _world(coping=["drunkard"], savings=-5_000.0)
    CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    # Negative savings untouched — debt is FinancesAgent's lane.
    assert prot.finances.liquid_savings == -5_000.0


def test_drunkard_bleed_skipped_while_incarcerated() -> None:
    ws, prot = _world(coping=["drunkard"], savings=100_000.0)
    # Attach an incarcerated LifeContext to the world transient.
    object.__setattr__(ws, "_life_context", LifeContext(
        status="incarcerated",
        driving_cause="robbery",
        remaining_sentence_years=5,
        sentence_year_of_term=1,
        sentence_total_years=6,
        allowed_event_categories=frozenset({"health"}),
        suppressed_agents=frozenset(),
        income_must_be_zero=True,
        investment_growth_factor=0.0,
        active_conviction=None,
    ))
    CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    # No bar tab in prison — savings frozen.
    assert prot.finances.liquid_savings == 100_000.0


# ---------------------------------------------------------------------- #
# workaholic — income gain (the tradeoff) + relationship neglect          #
# ---------------------------------------------------------------------- #


def test_workaholic_banks_extra_savings_when_employed() -> None:
    """The workaholic tradeoff: extra earnings land in the liquid_savings
    STOCK (persists + compounds) rather than annual_income (which
    FinancesAgent recomputes from Mincer each tick)."""
    ws, prot = _world(coping=["workaholic"], income=80_000.0, savings=100_000.0, employed=True)
    CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    # +5% of annual income (80k) banked = +4000.
    assert prot.finances.liquid_savings == pytest.approx(104_000.0)


def test_workaholic_no_savings_bonus_when_unemployed() -> None:
    ws, prot = _world(coping=["workaholic"], income=80_000.0, savings=100_000.0, employed=False)
    CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    assert prot.finances.liquid_savings == 100_000.0


def test_workaholic_erodes_tie_affection() -> None:
    ws, prot = _world(coping=["workaholic"], ties=3, tie_affection=50.0)
    CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    for i in range(3):
        rel = ws.graph.get("p", f"friend_{i}")
        assert rel.affection == pytest.approx(47.0)  # -3.0 neglect


# ---------------------------------------------------------------------- #
# isolated — withdrawal                                                   #
# ---------------------------------------------------------------------- #


def test_isolated_decays_affection_and_salience() -> None:
    ws, prot = _world(coping=["isolated"], ties=2, tie_affection=50.0)
    CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    rel = ws.graph.get("p", "friend_0")
    assert rel.affection == pytest.approx(46.0)  # -4.0
    assert rel.salience == pytest.approx(2.88)   # 3.0 - 0.12


def test_estrangement_event_fires_on_crossing_into_negative() -> None:
    """A tie crossing from non-negative affection into < 0 under
    withdrawal emits a one-shot 'Drifted apart' event."""
    ws, prot = _world(coping=["isolated"], ties=1, tie_affection=2.0)
    events = CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    estrangements = [e for e in events if "estrangement" in e.tags]
    assert len(estrangements) == 1
    assert estrangements[0].origin == "agent:coping_cascade"
    assert ws.graph.get("p", "friend_0").affection < 0.0


def test_estrangement_event_does_not_refire_when_already_negative() -> None:
    """A tie already estranged (affection < 0) keeps decaying but does
    NOT emit a fresh estrangement event."""
    ws, prot = _world(coping=["isolated"], ties=1, tie_affection=-5.0)
    events = CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    assert [e for e in events if "estrangement" in e.tags] == []


# ---------------------------------------------------------------------- #
# stress bump                                                             #
# ---------------------------------------------------------------------- #


def test_coping_traits_bump_stress() -> None:
    ws, prot = _world(coping=["drunkard", "workaholic"])
    prot.health.stress_load = 0.3
    CopingCascadeAgent().tick(ws, ws.current_year, _rng_factory(ws))
    # drunkard 0.015 + workaholic 0.02 = 0.035.
    assert prot.health.stress_load == pytest.approx(0.335)


# ---------------------------------------------------------------------- #
# recovery (phoenix)                                                      #
# ---------------------------------------------------------------------- #


def _therapy_event(ws: WorldState) -> None:
    from aetherweave.models import Event
    ws.event_log.append(Event(
        year=ws.current_year,
        category="health",
        title="Started therapy",
        description="x",
        tags=["therapy", "recovery"],
        origin="agent:therapy",
    ))


def test_recovery_sheds_trait_when_healing() -> None:
    """In therapy + low stress + high mental → eventually sheds a trait."""
    ws, prot = _world(coping=["drunkard"], seed=3)
    prot.health.stress_load = 0.2   # below ceiling
    prot.health.mental_stability = 85.0  # above floor
    agent = CopingCascadeAgent()
    shed = False
    for offset in range(40):
        ws.current_year = 2025 + offset
        _therapy_event(ws)
        events = agent.tick(ws, ws.current_year, _rng_factory(ws))
        if any("phoenix" in e.tags for e in events):
            shed = True
            break
    assert shed, "40 healing years and never recovered"
    assert "drunkard" in prot.shed_coping_traits
    assert "drunkard" not in prot.coping_traits


def test_no_recovery_without_therapy() -> None:
    ws, prot = _world(coping=["drunkard"], seed=3)
    prot.health.stress_load = 0.2
    prot.health.mental_stability = 85.0
    agent = CopingCascadeAgent()
    for offset in range(40):
        ws.current_year = 2025 + offset
        # No therapy event emitted.
        agent.tick(ws, ws.current_year, _rng_factory(ws))
    assert prot.shed_coping_traits == []
    assert "drunkard" in prot.coping_traits


def test_no_recovery_when_stress_high() -> None:
    ws, prot = _world(coping=["drunkard"], seed=3)
    prot.health.mental_stability = 85.0
    agent = CopingCascadeAgent()
    for offset in range(20):
        ws.current_year = 2025 + offset
        prot.health.stress_load = 0.8  # above ceiling, reset each year
        _therapy_event(ws)
        agent.tick(ws, ws.current_year, _rng_factory(ws))
    assert prot.shed_coping_traits == []


# ---------------------------------------------------------------------- #
# determinism                                                             #
# ---------------------------------------------------------------------- #


def test_recovery_deterministic_across_runs() -> None:
    """Two identical worlds recover in the same year."""
    def run(seed: int) -> int | None:
        ws, prot = _world(coping=["isolated"], seed=seed)
        prot.health.stress_load = 0.2
        prot.health.mental_stability = 85.0
        agent = CopingCascadeAgent()
        for offset in range(40):
            ws.current_year = 2025 + offset
            _therapy_event(ws)
            events = agent.tick(ws, ws.current_year, _rng_factory(ws))
            if any("phoenix" in e.tags for e in events):
                return ws.current_year
        return None

    assert run(11) == run(11)
