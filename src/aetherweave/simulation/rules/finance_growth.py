"""Finance growth + asset-forfeiture pure rules.

The $1B → $1.02B mystery premium used to live as a hard-coded ``* 1.02``
hidden inside ``tick_finances``. This module makes the growth step
explicit, parameterised, and scalable by a LifeContext factor so
incarceration can freeze it. It also adds the forfeiture rule so a
conviction on a major crime confiscates a documented share of liquid
savings.

Both helpers are pure functions of FinancesState — no world mutation,
no randomness. They return new FinancesState copies so callers can
chain them inside agent ticks or builder mutations with confidence.
"""
from __future__ import annotations

from aetherweave.models.finances import FinancesState
from aetherweave.models import money

# WHY: 5% nominal yield is the long-run broad-market real-return proxy
# (the original 2% was post-inflation and inconsistent with the engine's
# nominal accounting). 100k floor keeps subsistence accounts from
# compounding ahead of wage growth.
PASSIVE_GROWTH_RATE: float = 0.05
PASSIVE_GROWTH_FLOOR: float = 100_000.0

# WHY: civil-forfeiture statutes routinely seize 25-50% of liquid
# proceeds traceable to a forfeitable predicate offense. 30% is a
# documented middle of the band.
ASSET_FORFEITURE_RATE: float = 0.30
FORFEITURE_KINDS: frozenset[str] = frozenset(
    {
        "robbery",
        "fraud",
        "embezzlement",
        "drug_kingpin",
        "cartel",
        "human_trafficking",
    }
)


def apply_passive_growth(
    finances: FinancesState,
    *,
    growth_factor: float = 1.0,
) -> FinancesState:
    """Return a new FinancesState with passive savings growth applied.

    ``growth_factor`` scales the realized growth — 1.0 is the normal
    yield, 0.0 freezes assets (e.g. during incarceration), 0.5 halves
    them, etc. Only the portion of liquid_savings ABOVE
    ``PASSIVE_GROWTH_FLOOR`` compounds; subsistence balances are
    insulated from the compounding step.
    """
    if finances.liquid_savings <= PASSIVE_GROWTH_FLOOR or growth_factor <= 0.0:
        return finances.model_copy()
    if money.historical_replay():
        growable = finances.liquid_savings - PASSIVE_GROWTH_FLOOR
        new_savings = finances.liquid_savings + growable * PASSIVE_GROWTH_RATE * growth_factor
        return finances.model_copy(update={"liquid_savings": new_savings})
    growable = finances.cents("liquid_savings") - money.round_cents(PASSIVE_GROWTH_FLOOR)
    new = finances.model_copy(deep=True)
    new.post("liquid_savings", credit=money.ratio(growable, money.decimal(PASSIVE_GROWTH_RATE) * money.decimal(growth_factor)))
    return new



def apply_asset_forfeiture(
    finances: FinancesState,
    crime_kind: str,
) -> tuple[FinancesState, float]:
    """Return (new_finances, amount_seized).

    Seizes ``ASSET_FORFEITURE_RATE`` of current liquid_savings when
    ``crime_kind`` is in ``FORFEITURE_KINDS``; otherwise returns the
    finances unchanged and zero seizure.
    """
    if crime_kind not in FORFEITURE_KINDS:
        return (finances.model_copy(), 0.0)
    seized = money.ratio(finances.cents("liquid_savings"), ASSET_FORFEITURE_RATE)
    new = finances.model_copy(deep=True)
    new.post("liquid_savings", debit=seized)
    return new, seized / 100



__all__ = [
    "PASSIVE_GROWTH_RATE",
    "PASSIVE_GROWTH_FLOOR",
    "ASSET_FORFEITURE_RATE",
    "FORFEITURE_KINDS",
    "apply_passive_growth",
    "apply_asset_forfeiture",
]
