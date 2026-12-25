"""Observe existing transient journal after successful decisions. Never change state."""
from unittest.mock import patch
import engine_case
import lifetime
from observe import verify
from aetherweave.simulation.life_context import derive_life_context


def audit(state, action, args):
    before = state.world.protagonist() if state.world else None
    card = execute(state, action, args)
    if action in lifetime.YEARS:
        actor = state.world.protagonist()
        assert before.id == actor.id
        entries = actor.finances._money_journal
        assert len(entries) <= 256
        fields = ("liquid_savings", "debt_principal", "annual_income")
        current = {f: before.finances.cents(f) for f in fields}
        opening = current.copy()
        for row in entries:
            op, field, *a = row
            if field not in current:
                continue
            if op == "post":
                start, credit, debit, end = a
                assert start + credit - debit == end
            else:
                donor, recipient, _, x, y, amount, xx, yy = a
                assert xx == x - amount and yy == y + amount and donor != recipient
                assert (op == "donor" and actor.id == donor) or (op == "recipient" and actor.id == recipient)
                start, end = (x, xx) if op == "donor" else (y, yy)
            assert current[field] == start
            current[field] = end
        assert current == {f: actor.finances.cents(f) for f in fields}
        budget = card["year_summary"]["finances"]["budget"]
        context = derive_life_context(state.world)
        if budget and current["annual_income"] != budget["gross_cents"]:
            gross = budget["gross_cents"]
            income = [r for r in entries if r[1] == "annual_income"]
            assert current["annual_income"] == 0 and context.income_must_be_zero
            assert income[-1] == ("post", "annual_income", gross, 0, gross, 0)
        lifetime.emit(seed=state.world.seed, posting_rev=state.revision, postings=entries,
                      movements=verify(card,actor,entries,opening,current),
                      actor=actor.id, context=context.status, opening=opening, closing=current)
    return card


execute = engine_case.api.execute
if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with patch.object(engine_case.api, "execute", audit):
        for seed in range(571001,571013):
            lifetime.emit(seed=seed, stop=lifetime.run(seed))
