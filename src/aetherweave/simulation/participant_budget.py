"""One explicitly tracked NPC's prospective budget; not a world economy.

No retroactive earnings, balances, debts, contributions, expenses or assumed
pensions. Existing recorded stock values are the modeled opening balance,
even when the legacy account started at zero. No claim of historical account
activity or real financial data. Sources are the fictional character's
recorded job, family graph, health condition and balance-sheet model.

The goal owner must persist the participant ID, budget start provenance and
returned completed-year marker atomically with the event. The function
refuses absent, duplicate or missed markers; it is callable only on the
staged v2 world before its ordinary annual increment.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from aetherweave.models import Event, WorldState, money
from aetherweave.models.family import FamilyTree
from aetherweave.simulation.budget_policy import allocate
from aetherweave.simulation.life_context import HOSPITALIZED_SEVERITY_THRESHOLD

POLICY_ID = "participant_independent_budget_v1"
BASELINE = "recorded opening balance-sheet stocks; no prior earnings or expenses inferred"
ESSENTIAL_CENTS = 1_800_000
DEPENDENT_CENTS = 400_000
HEALTH_CENTS = 300_000
MAX_DEPENDENTS = 16
DISCRETIONARY_RATE = Decimal("0.70")


@dataclass(frozen=True)
class BudgetQuote:
    known: bool
    reason: str
    participant_id: str
    year: int
    policy: str = POLICY_ID
    opening_balance_basis: str = BASELINE
    status: str | None = None
    owned_liquid_cents: int | None = None
    debt_cents: int | None = None
    reserve_cents: int | None = None
    eligible_readiness_cents: int | None = None
    dependent_ids: tuple[str, ...] = ()
    projected_gross_cents: int | None = None
    projected_after_tax_cents: int | None = None
    projected_tax_cents: int | None = None
    modeled_essential_cents: int | None = None
    projected_discretionary_cents: int | None = None
    projected_interest_cents: int | None = None
    projected_debt_service_cents: int | None = None
    projected_savings_cents: int | None = None
    projected_draw_cents: int | None = None
    projected_unmet_cents: int | None = None


@dataclass(frozen=True)
class BudgetResult:
    quote: BudgetQuote
    completed_year: int
    cash_after_cents: int
    debt_after_cents: int
    annual_income_cents: int
    event: Event


class BudgetUnavailable(ValueError):
    """The requested modeled participant budget lacks qualified inputs."""


def _dependents(world: WorldState, cid: str) -> tuple[str, ...]:
    # Missing or unresolved parent/child records are not silently treated
    # as an absence of dependents.
    for (a, b), edge in world.graph.edges.items():
        if cid not in (a, b) or a == b:
            continue
        if any(h.get("kind") in {"parent_child", "child_parent"} for h in edge.history):
            if a not in world.characters or b not in world.characters:
                raise BudgetUnavailable("unknown_dependent_record")
            if world.characters[a].birth_year == world.characters[b].birth_year:
                raise BudgetUnavailable("ambiguous_dependent_record")
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    children = []
    for child_id in tree.children_of(cid):
        child = world.characters.get(child_id)
        if child is None or child.birth_year > world.current_year:
            raise BudgetUnavailable("unknown_dependent_record")
        if child.death_year is None and 0 <= world.current_year-child.birth_year < 18:
            children.append(child_id)
        if len(children) > MAX_DEPENDENTS:
            raise BudgetUnavailable("dependent_capacity_exceeded")
    return tuple(children)


def _status(world: WorldState, char) -> str:
    year = world.current_year
    if any(cr.caught and cr.sentence_years > 0 and
           cr.year <= year < cr.year+cr.sentence_years for cr in char.criminal_history):
        return "incarcerated"
    if any(c.severity >= HOSPITALIZED_SEVERITY_THRESHOLD for c in char.health.chronic_conditions):
        return "hospitalized"
    if char.career.current_occupation is None:
        return "retired" if year-char.birth_year >= 67 else "unemployed"
    return "employed"


def _wage_source_known(char) -> bool:
    occ = char.career.current_occupation
    if occ is None:
        return True  # no recorded paid job, prospective gross deliberately zero
    if occ.income_unit is not None or occ.income_cents is not None:
        return True
    for e in reversed(char.career.history):
        if e.kind not in {"hire", "pivot", "fire"}:
            continue
        return (e.kind != "fire" and e.title == occ.title and e.notes.startswith(
            ("entry-level into ", "pivot from ", "npc-bg hire into ",
             "npc-bg pivot to ", "authored pivot from ")))
    return False


def quote(world: WorldState, participant_id: str, *, reserve_cents: int = 0) -> BudgetQuote:
    """Readonly projected next annual budget. Known means qualified model inputs."""
    year = world.current_year
    if type(participant_id) is not str or not participant_id or len(participant_id) > 200:
        raise ValueError("Invalid participant identifier")
    money.checked(reserve_cents)
    char = world.characters.get(participant_id)
    if (world.schema_version < 2 or char is None or participant_id == world.protagonist_id
            or char.is_protagonist or char.death_year is not None
            or year-char.birth_year < 18):
        return BudgetQuote(False, "ineligible_participant", participant_id, year)
    if not _wage_source_known(char):
        return BudgetQuote(False, "unknown_wage_unit", participant_id, year)
    try:
        fin = char.finances
        # Legacy defaults are admitted only as modeled opening stocks.
        fin._cent_map()
        status = _status(world, char)
        deps = _dependents(world, participant_id)
        cash, debt = fin.cents("liquid_savings"), fin.cents("debt_principal")
        wage = char.career.wage_cents()
        if status == "incarcerated":
            gross, debt_after_interest, essential = 0, debt, 0
        else:
            gross = money.ratio(wage, Decimal("0.50")) if status == "hospitalized" else wage
            debt_after_interest = money.ratio(debt, Decimal(1)+money.decimal(fin.debt_rate))
            essential = ESSENTIAL_CENTS + len(deps)*DEPENDENT_CENTS
            if status == "hospitalized":
                essential += HEALTH_CENTS
        allocation = allocate(gross, cash, debt_after_interest,
                              essential_cents=essential, discretionary_rate=DISCRETIONARY_RATE)
        # Bound the entire candidate before any posts.
        money.checked(cash+allocation.savings_credit_cents-allocation.savings_draw_cents)
        money.checked(debt_after_interest-allocation.debt_payment_cents)
    except BudgetUnavailable as exc:
        return BudgetQuote(False, str(exc), participant_id, year)
    except (ValueError, ArithmeticError, TypeError):
        return BudgetQuote(False, "invalid_financial_input", participant_id, year)
    return BudgetQuote(
        True, "modeled_prospective_budget", participant_id, year,
        status=status, owned_liquid_cents=cash, debt_cents=debt,
        reserve_cents=reserve_cents, eligible_readiness_cents=max(0,cash-reserve_cents),
        dependent_ids=deps, projected_gross_cents=gross,
        projected_after_tax_cents=allocation.after_tax_cents,
        projected_tax_cents=allocation.tax_cents, modeled_essential_cents=essential,
        projected_discretionary_cents=allocation.discretionary_cents,
        projected_interest_cents=debt_after_interest-debt,
        projected_debt_service_cents=allocation.debt_payment_cents,
        projected_savings_cents=allocation.savings_credit_cents,
        projected_draw_cents=allocation.savings_draw_cents,
        projected_unmet_cents=allocation.unmet_cents,
    )


def advance_participant_budget(
    world: WorldState, participant_id: str, *, completed_year: int,
    started_year: int, last_budget_year: int | None, reserve_cents: int = 0,
) -> BudgetResult:
    """Post one modeled annual budget within the caller's detached turn.

    Caller must append event and persist completed_year with exact goal
    state. No new borrowing; unmet future costs remain explicit. No passive
    return/asset appreciation is modeled for this scoped NPC budget.
    """
    if (type(completed_year) is not int or type(started_year) is not int
            or (last_budget_year is not None and type(last_budget_year) is not int)
            or completed_year != world.current_year
            or completed_year != (started_year if last_budget_year is None else last_budget_year+1)
            or (last_budget_year is not None and last_budget_year < started_year)):
        raise BudgetUnavailable("invalid_or_duplicate_budget_year")
    if any(event.origin == "rule:participant_budget" and event.year == completed_year
           and participant_id in event.involved for event in world.event_log):
        raise BudgetUnavailable("duplicate_budget_event")
    q = quote(world, participant_id, reserve_cents=reserve_cents)
    if not q.known:
        raise BudgetUnavailable(q.reason)
    char = world.characters[participant_id]
    fin = char.finances.model_copy(deep=True)
    fin.set_cents("annual_income", q.projected_gross_cents)
    fin.post("debt_principal", credit=q.projected_interest_cents)
    fin.post("debt_principal", debit=q.projected_debt_service_cents)
    fin.post("liquid_savings", debit=q.projected_draw_cents)
    fin.post("liquid_savings", credit=q.projected_savings_cents)
    cash_after, debt_after = fin.cents("liquid_savings"), fin.cents("debt_principal")
    if (cash_after != q.owned_liquid_cents + q.projected_savings_cents - q.projected_draw_cents
            or debt_after != q.debt_cents + q.projected_interest_cents - q.projected_debt_service_cents):
        raise ValueError("Participant budget posting mismatch")
    # Receipt relates exclusively to this person's stock, not joint ownership.
    # Amount facts are integer cents in event impacts (exactly representable
    # within the M1 bound); no narration of private protagonist data.
    event = Event(year=completed_year, category="world", title="Participant annual budget",
                  description=f"{char.name}'s modeled annual budget was applied from recorded opening stocks. No prior earnings or new borrowing were assumed.",
                  involved=[participant_id], origin="rule:participant_budget",
                  tags=["participant_budget", POLICY_ID, q.status],
                  impacts={
                      "budget_cash_before_cents": float(q.owned_liquid_cents),
                      "budget_cash_after_cents": float(cash_after),
                      "budget_debt_before_cents": float(q.debt_cents),
                      "budget_debt_after_cents": float(debt_after),
                      "budget_gross_cents": float(q.projected_gross_cents),
                      "budget_tax_cents": float(q.projected_tax_cents),
                      "budget_essential_cents": float(q.modeled_essential_cents),
                      "budget_discretionary_cents": float(q.projected_discretionary_cents),
                      "budget_interest_cents": float(q.projected_interest_cents),
                      "budget_debt_service_cents": float(q.projected_debt_service_cents),
                      "budget_savings_cents": float(q.projected_savings_cents),
                      "budget_draw_cents": float(q.projected_draw_cents),
                      "budget_unmet_cents": float(q.projected_unmet_cents),
                      "budget_borrowing_cents": 0.0,
                  })
    char.finances = fin
    return BudgetResult(q, completed_year, cash_after, debt_after,
                        q.projected_gross_cents, event)


def include_tracked_participant(world: WorldState, selected: list, max_n: int) -> list:
    """Preserve NPC tick bounds while an agreed participant remains relevant.

    The original ranked list is unchanged when no active agreement exists.
    A missing tracked living adult uses at most the final existing slot; this
    does not increase any specialist's population budget or tick twice.
    """
    goal = world.shared_ambition
    if max_n <= 0 or world.schema_version != 2 or goal is None or goal.status != "active":
        return selected
    terms = goal.current_terms
    char = world.characters.get(terms.participant_id)
    if (terms.protagonist_id != world.protagonist_id or char is None or char.is_protagonist or
            char.death_year is not None or world.current_year-char.birth_year < 18 or
            any(existing.id == char.id for existing in selected)):
        return selected
    return [*selected[:max_n-1],char]
