"""CareerCatalogExpansionAgent unit tests.

Validates:
  - The shipped occupations_catalog.yaml loads with at least 25 entries,
    every required canonical occupation present, and bounded income +
    prestige fields.
  - The agent's tick() is a deterministic no-op: returns an empty event
    list and does NOT mutate the protagonist or append to the event log.
  - The catalog loader fails closed on a malformed YAML payload.
"""
from __future__ import annotations

from pathlib import Path

from aetherweave.agents.base import RngFactory
from aetherweave.agents.career_catalog_agent import (
    CareerCatalogExpansionAgent,
    load_occupation_catalog,
)
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.utils.rng import make_rng

# Mirrored from the task spec — every id below MUST appear in the catalog
# so downstream consumers can look them up by stable key.
_REQUIRED_IDS: frozenset[str] = frozenset({
    "software_engineer", "doctor", "teacher", "electrician", "chef",
    "accountant", "lawyer", "nurse", "mechanic", "social_worker",
    "pilot", "journalist", "professor", "salesperson", "designer",
    "dentist", "paramedic", "librarian", "scientist", "architect",
    "manager", "farmer", "real_estate_agent", "financial_advisor",
    "marketing_manager",
})


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(seed: int = 1, *, year: int = 2000) -> WorldState:
    prot_id = "prot"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=year - 30,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_catalog_loads_with_required_canonical_occupations() -> None:
    """The shipped occupations_catalog.yaml ships >= 25 entries with the
    full canonical id set; every entry sits inside the 30k..300k income
    band and a [0, 1] prestige band."""
    catalog = load_occupation_catalog()
    assert len(catalog) >= 25
    ids = {occ.id for occ in catalog}
    missing = _REQUIRED_IDS - ids
    assert not missing, f"missing canonical occupations: {sorted(missing)}"
    for occ in catalog:
        assert 30_000 <= occ.income <= 300_000, f"{occ.id} income out of band: {occ.income}"
        assert 0.0 <= occ.prestige <= 1.0, f"{occ.id} prestige out of band: {occ.prestige}"
        assert occ.title and occ.sector, f"{occ.id} missing title or sector"


def test_tick_is_noop_and_returns_empty() -> None:
    """tick() must return [] and leave the protagonist + event log alone.

    The placeholder agent's only side effect is reserving the
    career_catalog rng stream and validating the catalog; neither
    should perturb the world.
    """
    ws = _solo_world(seed=7, year=2000)
    pre_event_log_len = len(ws.event_log)
    pre_occupation = ws.protagonist().career.current_occupation
    pre_human_capital = ws.protagonist().career.human_capital
    pre_fame = ws.protagonist().fame_score

    agent = CareerCatalogExpansionAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    assert events == []
    assert len(ws.event_log) == pre_event_log_len
    assert ws.protagonist().career.current_occupation == pre_occupation
    assert ws.protagonist().career.human_capital == pre_human_capital
    assert ws.protagonist().fame_score == pre_fame


def test_loader_fails_closed_on_malformed_catalog(tmp_path: Path) -> None:
    """A YAML file missing the 'occupations' top-level key must raise
    ValueError at load — silent empty-catalog shipping is unacceptable."""
    bad = tmp_path / "bad_catalog.yaml"
    bad.write_text("version: 1\nspecies: []\n")
    try:
        load_occupation_catalog(bad)
    except ValueError as exc:
        assert "occupations" in str(exc)
    else:
        raise AssertionError("expected ValueError for malformed catalog")


def test_agent_name_is_career_catalog() -> None:
    """Class-level name attribute must match the Director registration key."""
    agent = CareerCatalogExpansionAgent()
    assert agent.name == "career_catalog"
