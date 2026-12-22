"""CoherenceAgent + Director suppression wiring.

Validates the LifeContext gating contract: Director.run_year derives a
LifeContext, attaches it to ``world._life_context`` BEFORE the agent
fan-out, and refuses to call ``tick`` on any agent whose name appears
in ``ctx.suppressed_agents``. CoherenceAgent then emits the prison
marker and applies the persistent state changes (zeroed income,
cleared occupation).

These tests bypass the full default_director swarm — they wire only
the agents under test through a fresh Director so the suppression
contract can be observed without the noise of the full agent list.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.agents.career import CareerAgent
from aetherweave.agents.coherence_agent import CoherenceAgent
from aetherweave.agents.dating_agent import DatingAgent
from aetherweave.agents.finances_agent import FinancesAgent
from aetherweave.agents.travel_agent import TravelAgent
from aetherweave.agents.wedding_agent import WeddingAgent
from aetherweave.models import (
    Character,
    CrimeRecord,
    Event,
    FinancesState,
    TraitVector,
    WorldState,
)
from aetherweave.models.career import CareerState, Occupation
from aetherweave.models.education import EducationRecord
from aetherweave.simulation import Director


class _CallTracker(AgentBase):
    """Wraps another agent and records whether its tick fired this run.

    Adopts the wrapped agent's name so the Director's suppression lookup
    treats this stand-in identically to the original.
    """

    def __init__(self, inner_name: str) -> None:
        super().__init__(inner_name)
        self.calls: list[int] = []

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        self.calls.append(year)
        return []


def _make_world(
    *,
    seed: int = 7,
    current_year: int = 2030,
    birth_year: int = 1990,
    criminal_history: list[CrimeRecord] | None = None,
    with_job: bool = True,
    annual_income: float = 60_000.0,
    death_year: int | None = None,
) -> WorldState:
    prot_id = f"prot_{seed}"
    career = CareerState(
        current_occupation=Occupation(
            title="paralegal", sector="service", income=60.0, prestige=0.3,
        ) if with_job else None,
    )
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=TraitVector(),
        career=career,
        education_record=EducationRecord(years_attended=16),
        finances=FinancesState(annual_income=annual_income, liquid_savings=10_000.0),
        criminal_history=criminal_history or [],
        death_year=death_year,
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _suppressible_trackers() -> list[_CallTracker]:
    """The five agents the LifeContext is required to suppress during a
    sentence. Names mirror the live agent classes verbatim.
    """
    return [
        _CallTracker("career"),
        _CallTracker("finances"),
        _CallTracker("wedding"),
        _CallTracker("dating"),
        _CallTracker("travel"),
    ]


# -----------------------------------------------------------------------------
# 1. Free protagonist — all suppressible agents tick normally.
# -----------------------------------------------------------------------------
def test_free_protagonist_runs_all_agents() -> None:
    ws = _make_world()
    trackers = _suppressible_trackers()
    director = Director(ws, agents=list(trackers))
    director.run_year()
    for tracker in trackers:
        assert tracker.calls == [2030], (
            f"{tracker.name} should have ticked exactly once on a free protagonist"
        )


# -----------------------------------------------------------------------------
# 2. Incarcerated protagonist — Career/Finances/Wedding/Dating/Travel silent.
# -----------------------------------------------------------------------------
def test_incarcerated_protagonist_suppresses_career_finances_wedding_dating_travel() -> None:
    history = [CrimeRecord(year=2028, kind="armed_robbery", caught=True, sentence_years=10)]
    ws = _make_world(current_year=2030, criminal_history=history)
    trackers = _suppressible_trackers()
    director = Director(ws, agents=list(trackers))
    director.run_year()
    for tracker in trackers:
        assert tracker.calls == [], (
            f"{tracker.name} should be suppressed while incarcerated; calls={tracker.calls}"
        )


# -----------------------------------------------------------------------------
# 3. CoherenceAgent emits 'Year N of M behind bars' citing conviction kind.
# -----------------------------------------------------------------------------
def test_coherence_emits_year_n_of_m_with_conviction_kind() -> None:
    history = [CrimeRecord(year=2028, kind="armed_robbery", caught=True, sentence_years=10)]
    ws = _make_world(current_year=2030, criminal_history=history)
    director = Director(ws, agents=[CoherenceAgent()])
    res = director.run_year()
    prison_events = [
        ev for ev in res.events if "behind bars" in ev.title
    ]
    assert len(prison_events) == 1
    ev = prison_events[0]
    assert ev.title == "Year 3 of 10 behind bars"
    assert "armed_robbery" in ev.description
    assert "armed_robbery" in ev.tags
    assert ev.origin == "agent:coherence"


# -----------------------------------------------------------------------------
# 4. After CoherenceAgent ticks, prot.finances.annual_income == 0.
# -----------------------------------------------------------------------------
def test_coherence_zeroes_annual_income() -> None:
    history = [CrimeRecord(year=2028, kind="fraud", caught=True, sentence_years=4)]
    ws = _make_world(current_year=2029, criminal_history=history, annual_income=85_000.0)
    director = Director(ws, agents=[CoherenceAgent()])
    director.run_year()
    assert ws.protagonist().finances.annual_income == 0.0


# -----------------------------------------------------------------------------
# 5. After CoherenceAgent ticks, prot.career.current_occupation is None.
# -----------------------------------------------------------------------------
def test_coherence_clears_current_occupation() -> None:
    history = [CrimeRecord(year=2028, kind="fraud", caught=True, sentence_years=4)]
    ws = _make_world(current_year=2029, criminal_history=history, with_job=True)
    director = Director(ws, agents=[CoherenceAgent()])
    assert ws.protagonist().career.current_occupation is not None
    director.run_year()
    assert ws.protagonist().career.current_occupation is None


# -----------------------------------------------------------------------------
# 6. A free protagonist sees no prison events.
# -----------------------------------------------------------------------------
def test_free_protagonist_no_prison_events() -> None:
    ws = _make_world(current_year=2030)
    director = Director(ws, agents=[CoherenceAgent()])
    res = director.run_year()
    prison_events = [ev for ev in res.events if "behind bars" in ev.title]
    assert prison_events == []
    # And no state damage either — the occupation stays put and income
    # is left alone (the agent only acts on incarcerated status).
    assert ws.protagonist().career.current_occupation is not None
    assert ws.protagonist().finances.annual_income == 60_000.0


# -----------------------------------------------------------------------------
# 7. A deceased protagonist sees no events from the suppressed agents.
# -----------------------------------------------------------------------------
def test_deceased_protagonist_suppresses_all_swarm_agents() -> None:
    # Death already recorded — Director short-circuits run_year. We
    # validate suppression by deriving LifeContext directly here and
    # confirming the same five suppressible agents appear in the
    # deceased context's suppressed set.
    from aetherweave.simulation.life_context import derive_life_context
    ws = _make_world(current_year=2030, death_year=2029)
    ctx = derive_life_context(ws)
    assert ctx.status == "deceased"
    for agent_name in ("career", "finances", "wedding", "dating", "travel"):
        assert agent_name in ctx.suppressed_agents, (
            f"deceased LifeContext must suppress {agent_name}"
        )


# -----------------------------------------------------------------------------
# 8. Ten ticks of a 10-year sentence emit exactly 10 prison events with N=1..10.
# -----------------------------------------------------------------------------
def test_ten_year_sentence_emits_ten_markers_n_one_through_ten() -> None:
    history = [CrimeRecord(year=2028, kind="murder", caught=True, sentence_years=10)]
    ws = _make_world(
        current_year=2028,
        criminal_history=history,
        birth_year=1990,
    )
    director = Director(ws, agents=[CoherenceAgent()])
    titles: list[str] = []
    for _ in range(10):
        res = director.run_year()
        prison = [ev for ev in res.events if "behind bars" in ev.title]
        assert len(prison) == 1, f"missed a marker at year {ws.current_year - 1}"
        titles.append(prison[0].title)
    assert titles == [
        f"Year {n} of 10 behind bars" for n in range(1, 11)
    ]
