from decimal import Decimal
import pytest
from aetherweave.models.finances import FinancesState
from aetherweave.models.money import MAX_CENTS, round_cents, verify_transition, migrate_world
from aetherweave.simulation.engine import create_initial_world, default_director


def test_legacy_read_unchanged_and_deterministic_tie_even():
    f = FinancesState(liquid_savings=12.345)
    before = f.model_dump_json()
    assert "money_cents" not in before
    assert FinancesState.model_validate_json(before).model_dump_json() == before
    assert round_cents(Decimal("12.345")) == 1234
    assert round_cents(Decimal("12.355")) == 1236
    f.canonicalize()
    with pytest.raises(ValueError):
        f.liquid_savings = 900
    f.post("liquid_savings", credit=1)
    assert f.cents("liquid_savings") == 1235
    assert f.liquid_savings == 12.35


@pytest.mark.parametrize("value",[-0.001,float("inf"),float("nan"),True,MAX_CENTS/100+1])
def test_bad_legacy_refused(value):
    with pytest.raises(ValueError):
        round_cents(value)


def test_transfer_exact_accounts_and_forged_identity_refused():
    old = create_initial_world(42)
    a = old.protagonist(); b = next(x for x in old.characters.values() if x.id != a.id)
    a.finances.liquid_savings = 100.01
    next_world = old.model_copy(deep=True)
    migrate_world(next_world)
    donor, recipient = next_world.characters[a.id], next_world.characters[b.id]
    donor.finances.transfer_to(recipient.finances, 3333, donor_id=a.id, recipient_id=b.id)
    verify_transition(old, next_world)
    assert donor.finances.cents("liquid_savings") == 6668
    assert recipient.finances.cents("liquid_savings") == 3333
    forged = next_world.model_copy(deep=True)
    rec = list(forged.characters[b.id].finances._money_journal[-1]); rec[3] = "forged"
    forged.characters[b.id].finances._money_journal[-1] = tuple(rec)
    with pytest.raises(ValueError):
        verify_transition(old, forged)
    assert old.protagonist().finances.liquid_savings == 100.01


def test_bounded_transfer_refuses_before_both_mutate():
    a = FinancesState(liquid_savings=2)
    b = FinancesState(liquid_savings=MAX_CENTS/100)
    before = a.model_dump_json(), b.model_dump_json()
    with pytest.raises(ValueError):
        a.transfer_to(b, 1)
    assert (a.model_dump_json(), b.model_dump_json()) == before


def test_new_world_migration_and_annual_exact_postings():
    world = create_initial_world(42)
    before = world.model_copy(deep=True)
    default_director(world).run_year(None)
    verify_transition(before, world)
    assert world.protagonist().finances.annual_income == 0
    assert world.protagonist().finances.money_cents is not None


def test_unchanged_legacy_world_noop_retains_bytes_but_raw_change_refuses():
    world = create_initial_world(42)
    world.protagonist().finances.liquid_savings = 12.345
    before = world.model_dump_json()
    copy = world.model_copy(deep=True)
    verify_transition(world, copy)
    assert copy.model_dump_json() == before
    copy.protagonist().finances.liquid_savings = 13
    with pytest.raises(ValueError):
        verify_transition(world, copy)


def test_invalid_legacy_snapshot_refused_nonmutating():
    from aetherweave.models.money import verify_snapshot
    world = create_initial_world(42)
    world.protagonist().finances.liquid_savings = -1
    before = world.model_dump_json()
    with pytest.raises(ValueError):
        verify_snapshot(world, canonical=False)
    assert world.model_dump_json() == before


def test_retired_float_calculator_refuses_canonical_account():
    from aetherweave.models.finances import FinancesState
    from aetherweave.simulation.rules.income import tick_finances
    f = FinancesState()
    f.canonicalize()
    import pytest
    with pytest.raises(ValueError, match="cannot mutate canonical"):
        tick_finances(f)
