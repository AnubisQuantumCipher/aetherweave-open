"""Transient links from the protagonist's ordered money journal to this year's writers."""
from dataclasses import dataclass, field
import json

from aetherweave.models import money

MAX_ROWS = 32
MAX_BYTES = 8192
_REVALUE = {"liquid_savings": "passive_growth", "debt_principal": "debt_interest",
            "real_estate_value": "property_revaluation", "depreciating_assets": "asset_depreciation"}


@dataclass
class Trace:
    actor: str
    year: int
    start: int
    stop: int | None = None
    marks: dict[int, tuple] = field(default_factory=dict)
    budget_start: int | None = None
    budget_stop: int | None = None


def mark(world, finances, start: int, writer: str) -> None:
    """Called only at the writer boundary. Store immutable rows, never a balance guess."""
    trace = getattr(world, "_annual_trace", None)
    if trace is None or trace.stop is not None:
        return
    journal = finances._money_journal
    stop = len(journal)
    if (trace.actor != world.protagonist_id or trace.year != world.current_year
            or not trace.start <= start <= stop or stop-start > MAX_ROWS-len(trace.marks)):
        raise ValueError("Invalid annual posting boundary")
    if writer == "budget":
        if trace.budget_start is not None:
            raise ValueError("Duplicate budget writer")
        trace.budget_start, trace.budget_stop = start, stop
    for index in range(start, stop):
        rec = journal[index]
        if index in trace.marks or rec[0] != "post":
            raise ValueError("Ambiguous annual posting source")
        label = _REVALUE[rec[1]] if writer == "revalue" else writer
        trace.marks[index] = (label, rec)


def _check_budget(trace, journal, offset, budget):
    start, stop = trace.budget_start, trace.budget_stop
    if budget is None:
        if start is not None or stop is not None:
            raise ValueError("Missing annual allocation")
        return
    if (type(start) is not int or type(stop) is not int or not offset <= start <= stop <= len(journal)
            or budget["event_year"] != trace.year):
        raise ValueError("Invalid annual allocation boundary")
    cash, debt = "liquid_savings", "debt_principal"
    expected = []
    balances = {cash: budget["cash_before_cents"], debt: budget["debt_before_cents"]}
    for key, credit, debit in (
        (debt, 0, budget["debt_service_cents"]), (cash, budget["savings_cents"], 0),
        (cash, 0, budget["draw_cents"]), (debt, budget["borrowing_cents"], 0),
    ):
        if credit or debit:
            end = balances[key] + credit - debit
            expected.append(("post", key, balances[key], credit, debit, end))
            balances[key] = end
    if journal[start:stop] != expected:
        raise ValueError("Budget disagrees with annual postings")


def _entry(rec, reason, index):
    op, key, *args = rec
    if op == "post":
        start, credit, debit, end = args
    else:
        _, _, _, a, b, amount, x, y = args
        if op == "donor":
            start, credit, debit, end = a, 0, amount, x
        elif op == "recipient":
            start, credit, debit, end = b, amount, 0, y
        else:
            raise ValueError("Unknown posting kind")
        reason = "transfer_out" if op == "donor" else "transfer_in"
    return dict(index=index, account=key, source=reason, before_cents=start,
                credit_cents=credit, debit_cents=debit, after_cents=end)


def _validate_source(label, rec):
    if label == "unclassified":
        return
    if rec[0] != "post":
        raise ValueError("Wrong transfer classification")
    _, key, _start, credit, debit, end = rec
    if label == "budget":
        valid = key in ("liquid_savings", "debt_principal")
    elif label in ("income_basis", "income_clear"):
        valid = key == "annual_income" and (label != "income_clear" or end == 0)
    elif label in ("coping_cost", "extra_work_savings"):
        valid = key == "liquid_savings" and (debit > 0 if label == "coping_cost" else credit > 0)
    else:
        valid = _REVALUE.get(key) == label
    if not valid:
        raise ValueError("Invalid annual posting source")


def _rows(trace, journal, offset):
    if any(type(i) is not int or not offset <= i < len(journal) for i in trace.marks):
        raise ValueError("Out-of-turn posting mark")
    rows = []
    for pos in range(offset, len(journal)):
        rec = journal[pos]
        label, evidence = trace.marks.get(pos, ("unclassified", None))
        if pos in trace.marks and evidence != rec:
            raise ValueError("Changed posting evidence")
        in_budget = trace.budget_start is not None and trace.budget_start <= pos < trace.budget_stop
        if (label == "budget") != in_budget:
            raise ValueError("Wrong budget posting source")
        _validate_source(label, rec)
        rows.append(_entry(rec, label, pos-offset))
    return rows


def receipt(before, after, revision, budget):
    """Re-read only the new suffix. Restored snapshots have no writer evidence."""
    trace = getattr(after, "_annual_trace", None)
    if trace is None:
        return None
    opening = before.protagonist().finances
    closing = after.protagonist().finances
    offset = len(opening._money_journal)
    journal = closing._money_journal
    if (not isinstance(trace, Trace) or not isinstance(trace.marks, dict)
            or trace.actor != before.protagonist_id or trace.actor != after.protagonist_id
            or trace.year != before.current_year or after.current_year != trace.year+1
            or trace.start != offset or trace.stop != len(journal)
            or not 0 <= len(journal)-offset <= MAX_ROWS or len(trace.marks) > MAX_ROWS):
        raise ValueError("Invalid annual journal or capacity")
    money.verify_transition(before, after)
    _check_budget(trace, journal, offset, budget)
    rows = _rows(trace, journal, offset)
    result = dict(actor_id=trace.actor, year=trace.year, revision=revision, entries=rows,
                  income_open_cents=opening.cents("annual_income"),
                  income_close_cents=closing.cents("annual_income"),
                  note=("Ordered balance changes. Budget entries are already included in the annual totals. "
                        "Updating annual income does not pay cash again. "
                        "A transfer shows direction only. Unclassified means no source recorded."),
                  budget_event_index=budget["event_index"] if budget else None)
    if budget and result["income_close_cents"] != budget["gross_cents"]:
        from .life_context import derive_life_context
        context = derive_life_context(after)
        income = [r for r in rows if r["account"] == "annual_income"]
        if (not context.income_must_be_zero or not income or result["income_close_cents"] != 0
                or income[-1]["debit_cents"] != budget["gross_cents"]
                or income[-1]["source"] != "income_clear"):
            raise ValueError("Missing income clearance evidence")
        result["income_cleared_at_close"] = context.status
    if len(json.dumps(result, separators=(",", ":"), ensure_ascii=False).encode()) > MAX_BYTES:
        raise ValueError("Annual movement receipt exceeds capacity")
    return result
