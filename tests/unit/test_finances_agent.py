"""FinancesAgent unit tests.

Validates:
  - A clean balance sheet grows liquid savings year over year.
  - High debt with non-positive liquid savings emits a Bankruptcy event.
  - work_experience_years increments only when an occupation is held.
  - Healthy finances emit no event.
"""
from __future__ import annotations

from aetherweave.agents.finances_agent import FinancesAgent
from aetherweave.models import (
    Character,
    FinancesState,
    TraitVector,
    WorldState,
)
from aetherweave.models.career import CareerState, Occupation
from aetherweave.models.education import EducationRecord
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _make_world(
    *,
    seed: int = 2026,
    year: int = 2050,
    birth_year: int = 2000,
    finances: FinancesState | None = None,
    occupation: Occupation | None = None,
    education_years: int = 12,
) -> WorldState:
    prot_id = "prot_fin"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=birth_year,
        is_protagonist=True,
        traits=TraitVector(),
        career=CareerState(current_occupation=occupation),
        education_record=EducationRecord(years_attended=education_years),
        finances=finances or FinancesState(),
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_tick_grows_savings_when_debt_free() -> None:
    """Clean balance sheet + college schooling + some experience → savings rise."""
    ws = _make_world(
        finances=FinancesState(
            liquid_savings=5_000.0,
            education_years=16.0,
            work_experience_years=10.0,
        ),
        education_years=16,
        occupation=Occupation(title="engineer", sector="tech", income=80_000.0),
    )
    agent = FinancesAgent()
    pre_savings = ws.protagonist().finances.liquid_savings

    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    prot = ws.protagonist()
    assert events == []
    assert prot.finances.liquid_savings > pre_savings
    assert prot.finances.annual_income > 0.0
    assert prot.finances.debt_principal == 0.0


def test_bankruptcy_event_when_debt_overwhelms() -> None:
    """Debt > 5x annual_income with liquid_savings <= 0 → Bankruptcy event.

    tick_finances always pushes savings_rate_personal * income into
    liquid; with the rule default 0.10 and a positive Mincer wage,
    new_liquid > 0 always, so the bankruptcy branch is unreachable
    through the agent's default path. We monkeypatch the rule call to
    force savings_rate_personal=0 and exercise the event branch
    honestly.
    """
    import aetherweave.agents.finances_agent as fa
    original = fa.tick_finances

    def patched(finances, **kwargs):
        kwargs["savings_rate_personal"] = 0.0
        return original(finances, **kwargs)

    fa.tick_finances = patched  # type: ignore[assignment]
    try:
        ws = _make_world(
            finances=FinancesState(
                liquid_savings=0.0,
                debt_principal=800_000.0,
                debt_rate=0.05,
                education_years=12.0,
                work_experience_years=0.0,
            ),
            education_years=12,
            occupation=None,
        )
        agent = FinancesAgent()
        events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    finally:
        fa.tick_finances = original  # type: ignore[assignment]

    assert len(events) == 1
    ev = events[0]
    assert ev.title == "Bankruptcy"
    assert ev.category == "career"
    assert "bankruptcy" in ev.tags
    assert "finance" in ev.tags
    assert ev.ripple_horizon == 4
    assert ev.impacts.get("stress_load") == 0.2


def test_work_experience_increments_when_employed() -> None:
    """Holding an occupation bumps work_experience_years by 1."""
    ws = _make_world(
        finances=FinancesState(
            liquid_savings=1_000.0,
            education_years=14.0,
            work_experience_years=3.0,
        ),
        education_years=14,
        occupation=Occupation(title="nurse", sector="healthcare", income=60_000.0),
    )
    agent = FinancesAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert ws.protagonist().finances.work_experience_years == 4.0


def test_work_experience_static_when_unemployed() -> None:
    """No occupation → no experience accrual, even though the rule
    layer normally bumps it. The agent gates the bump on employment."""
    ws = _make_world(
        finances=FinancesState(
            liquid_savings=1_000.0,
            education_years=14.0,
            work_experience_years=3.0,
        ),
        education_years=14,
        occupation=None,
    )
    agent = FinancesAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert ws.protagonist().finances.work_experience_years == 3.0


def test_no_event_when_finances_healthy() -> None:
    """Healthy balance sheet + steady job → empty event list."""
    ws = _make_world(
        finances=FinancesState(
            liquid_savings=50_000.0,
            real_estate_value=300_000.0,
            debt_principal=20_000.0,
            education_years=16.0,
            work_experience_years=15.0,
        ),
        education_years=16,
        occupation=Occupation(title="engineer", sector="tech", income=90_000.0),
    )
    agent = FinancesAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events == []
