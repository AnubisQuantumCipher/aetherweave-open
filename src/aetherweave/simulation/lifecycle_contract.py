"""Narrow cross-specialist lifecycle contracts, evaluated before commit.

These are Python checks over the candidate; they are not whole-system proofs.
Existing persisted records are not rewritten. Explicit schema-1 replay is
untouched; the checks bind newly created annual and succession transitions.
"""
from __future__ import annotations

from aetherweave.models import WorldState, Event, money
from . import rental
from aetherweave.simulation.living_relationships import _pending
from aetherweave.models.shared_ambition import TERMINAL as GOAL_TERMINAL

_BUDGET_FIELDS = (
    "cash_before_cents", "cash_after_cents", "debt_before_cents", "debt_after_cents",
    "gross_cents", "tax_cents", "essential_cents", "discretionary_cents",
    "debt_service_cents", "savings_cents", "draw_cents", "borrowing_cents",
    "unmet_cents", "health_cost_cents", "dependent_count",
)


def verify_budget_receipt(event: Event) -> None:
    values = {}
    fields = ("full_essential_cents", "prepaid_rent_cents", "rent_step_index")
    adjusted = event.tags == ["finance", rental.BUDGET]
    if not adjusted and any(k in event.impacts for k in fields):
        raise ValueError("Unversioned housing adjustment")
    for field in _BUDGET_FIELDS + (fields if adjusted else ()):
        v = event.impacts.get(field)
        if type(v) not in (int, float) or not float(v).is_integer():
            raise ValueError("Invalid budget receipt amount")
        values[field] = money.checked(int(v))
    x = values
    prepaid = x.get("prepaid_rent_cents", 0)
    if adjusted and (prepaid != rental.PRICE
            or x["full_essential_cents"] != x["essential_cents"] + prepaid):
        raise ValueError("Invalid housing component")
    if (x["cash_before_cents"] + x["savings_cents"] - x["draw_cents"] != x["cash_after_cents"]
            or x["debt_before_cents"] - x["debt_service_cents"] + x["borrowing_cents"] != x["debt_after_cents"]
            or x["gross_cents"] - x["tax_cents"] + x["draw_cents"] + x["borrowing_cents"] + x["unmet_cents"]
            != x["essential_cents"] + x["discretionary_cents"] + x["debt_service_cents"] + x["savings_cents"]
            or x["tax_cents"] > x["gross_cents"]
            or x["borrowing_cents"] > 1_200_000
            or (x["borrowing_cents"] and x["debt_after_cents"] > 3_000_000)
            or x["dependent_count"] > 16
            or x["health_cost_cents"] not in (0, 300_000)
            or x["essential_cents"] + prepaid != 1_800_000 + 400_000*x["dependent_count"] + x["health_cost_cents"]):
        raise ValueError("Household budget receipt does not reconcile")


def verify_lifecycle_transition(before: WorldState, after: WorldState, action: str) -> None:
    """Annual closure and succession facts must agree across domains."""
    if after.schema_version != 2:
        return
    annual = action in {"play_one_year", "play_planned_year"}
    succession = action == "continue_as_heir"
    # Receipt is a pure, annual-only perception projection over the final
    # simulation state. Every same-year action (including succession) must
    # preserve it exactly. A new protagonist starts their sequence at their
    # next completed annual turn, never by rewriting an earlier receipt.
    if annual:
        from aetherweave.agents.inner_voice import record_annual_voice
        expected=after.model_copy(deep=False)
        expected.inner_voice_rotation=before.inner_voice_rotation
        record_annual_voice(expected,before.current_year)
        if expected.inner_voice_rotation!=after.inner_voice_rotation:
            raise ValueError("Annual inner-voice receipt does not match final-state projection")
    elif after.inner_voice_rotation!=before.inner_voice_rotation:
        raise ValueError("Same-year action changed the annual inner-voice receipt")
    if not annual and not succession:
        return
    pid = before.protagonist_id
    year = before.current_year
    prior = before.characters
    for cid, previous in prior.items():
        current = after.characters.get(cid)
        if current is None or current.birth_year != previous.birth_year:
            raise ValueError("Lifecycle removed or changed an existing identity")
        if previous.death_year is not None and current.death_year != previous.death_year:
            raise ValueError("Lifecycle changed a recorded death")
    if succession:
        # The existing authority proves direct graph-preserving identity
        # handoff; no inherited commitment may still authorize new actions.
        if any(pid in e.involved for e in _pending(after, settlement=True).values()):
            raise ValueError("Succession retained a deceased person's open promise")
        return
    new_events = after.event_log[len(before.event_log):]
    budgets = [e for e in new_events if "household_budget_v2" in e.tags or rental.BUDGET in e.tags]
    if len(budgets) > 1:
        raise ValueError("Duplicate annual household budget")
    from .budget_policy import wage_receipt
    if not budgets and getattr(after, "_annual_wage_basis", None) is not None:
        raise ValueError("Annual wage posting lacks its household receipt")
    for ev in budgets:
        if (ev.year != year or ev.actor_id != pid or ev.involved != [pid]
                or ev.origin != "agent:finances" or year-prior[pid].birth_year < 18):
            raise ValueError("Misattributed household budget")
        rental.check_link(ev, rental.settlement(before, pid, year))
        verify_budget_receipt(ev)
        if wage_receipt(after, ev) is None:
            raise ValueError("New annual budget lacks its wage basis")
    deceased = {cid for cid, old in prior.items()
                if old.death_year is None and after.characters[cid].death_year is not None}
    for cid in deceased:
        if after.characters[cid].death_year != year:
            raise ValueError("New death recorded outside completed year")
        if not any("death" in ev.tags and cid in ev.involved and ev.year == year for ev in new_events):
            raise ValueError("New death has no current turn evidence")
    for event in _pending(after, settlement=True).values():
        if deceased.intersection(event.involved):
            raise ValueError("Open promise involving a newly deceased person")
    p = after.characters[pid]
    if pid in deceased:
        if p.career.current_occupation is not None or p.finances.cents("annual_income") != 0 or p.health.vitality != 0:
            raise ValueError("Terminal life still has work, earned income or vitality")
    goal = after.shared_ambition
    if goal is not None and deceased.intersection((goal.current_terms.protagonist_id,
                                                   goal.current_terms.participant_id)):
        if goal.status not in GOAL_TERMINAL:
            raise ValueError("Open financial ambition involving a newly deceased person")
    journey = after.relationship_journey
    if journey is not None and deceased.intersection((journey.protagonist_id, journey.participant_id)):
        if journey.status in {"dating", "committed"}:
            raise ValueError("Open romantic journey involving a newly deceased person")
