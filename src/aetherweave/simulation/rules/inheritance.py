"""Pure heritable-inheritance rules for continue_as_child (CK3-style).

When the protagonist dies and the player continues as a living child, three
durable signals carry forward from the deceased parent into the heir:

* **Personality genetics** — a small fraction of each TraitVector axis is
  pulled toward the parent. The child's existing trait roll dominates
  (default child_weight=0.7); we add a 30% genetic tug plus a small
  per-axis noise term so seeded reruns still vary.
* **Dynastic wealth** — a fraction of the parent's net worth is poured
  into the heir's liquid savings. Other balance-sheet stocks (real
  estate, depreciating assets, debt) reset to the heir's existing
  values — this is the legal-inheritance shape, not a full identity
  copy.
* **Prestige reputation** — only the social-warmth and professional-esteem
  axes carry. Legal standing, fulfillment, and criminal record reset to
  the child's own value because those are personal histories, not
  hereditary.

All three functions are pure and RNG-isolated. The engine threads a
seeded :class:`random.Random` in so reruns under the same world seed
produce the same heir.
"""
from __future__ import annotations

import random

from aetherweave.models.finances import FinancesState
from aetherweave.models import money
from aetherweave.models.reputation import ReputationVector
from aetherweave.models.traits import TraitVector

# Per-axis noise band added on top of the weighted blend. Keeps seeded
# reruns reproducible (via the rng arg) while letting the heir's traits
# diverge from a clean midpoint.
_TRAIT_NOISE = 0.1
# TraitVector axes are bounded to [-2, +2] in the model; we clamp to the
# same range so the constructor never raises validate_assignment.
_TRAIT_LO = -2.0
_TRAIT_HI = 2.0
# Half of parent net_worth seeds the heir's liquid savings by default;
# per-call override available via continue_as_child(inheritance_rate=...).
DEFAULT_DYNASTIC_INHERITANCE_RATE: float = 0.5


def blend_traits(
    parent: TraitVector,
    child: TraitVector,
    *,
    child_weight: float = 0.7,
    rng: random.Random,
) -> TraitVector:
    """Blend ``parent`` into ``child`` with ``child_weight`` dominance.

    For every TraitVector axis::

        new = w * child + (1 - w) * parent + uniform(-_TRAIT_NOISE, +_TRAIT_NOISE)

    where ``w == child_weight``. Result is clamped to TraitVector's
    declared bounds. ``child_weight == 1.0`` returns the child exactly
    (no parent pull, no noise). ``child_weight == 0.0`` returns roughly
    the parent within the noise band.
    """
    if child_weight >= 1.0:
        # Exact passthrough — the noise term is suppressed so callers can
        # opt out of randomness entirely via w=1.0.
        return child.model_copy(deep=True)

    w = child_weight
    blended: dict[str, float] = {}
    for field_name in type(child).model_fields:
        c = getattr(child, field_name)
        p = getattr(parent, field_name)
        noise = rng.uniform(-_TRAIT_NOISE, _TRAIT_NOISE)
        v = w * c + (1.0 - w) * p + noise
        if v < _TRAIT_LO:
            v = _TRAIT_LO
        elif v > _TRAIT_HI:
            v = _TRAIT_HI
        blended[field_name] = v
    return TraitVector(**blended)


def inherit_dynastic_wealth(
    parent_finances: FinancesState | None,
    child_finances: FinancesState,
    *,
    inheritance_rate: float = DEFAULT_DYNASTIC_INHERITANCE_RATE,
) -> FinancesState:
    """Pour ``inheritance_rate`` of the parent's net worth into the heir.

    Returns a *new* FinancesState identical to ``child_finances`` except
    ``liquid_savings`` rises by ``max(0, parent_net_worth) * inheritance_rate``.
    Negative net worth (debt > assets) does not propagate — heirs do not
    inherit debt in this model. ``parent_finances is None`` returns the
    child unchanged (the engine uses this when the deceased had no
    finances component attached).
    """
    if parent_finances is None:
        return child_finances.model_copy(deep=True)
    if parent_finances.money_cents is not None or child_finances.money_cents is not None:
        raise ValueError("Canonical inheritance requires estate settlement")
    bequest = max(0.0, parent_finances.net_worth) * inheritance_rate
    return child_finances.model_copy(
        update={"liquid_savings": child_finances.liquid_savings + bequest}
    )


def inherit_reputation(
    parent_rep: ReputationVector,
    child_rep: ReputationVector,
    *,
    prestige_carry: float = 0.3,
) -> ReputationVector:
    """Carry a fraction of the parent's social + professional standing.

    Only the ``social`` and ``professional`` axes blend forward
    (prestige is hereditary in this sim). ``legal``, ``fulfillment``,
    and ``criminal_record`` stay at the child's existing values — these
    are personal histories, not bloodline traits.

    The blend uses the same shape as :func:`blend_traits` (child
    dominant) but with no noise: prestige carry is a deterministic
    legal-style transfer, not a personality roll.
    """
    w = 1.0 - prestige_carry
    new_social = w * child_rep.social + prestige_carry * parent_rep.social
    new_professional = w * child_rep.professional + prestige_carry * parent_rep.professional

    def _clamp(v: float) -> float:
        if v < -1.0:
            return -1.0
        if v > 1.0:
            return 1.0
        return v

    return ReputationVector(
        legal=child_rep.legal,
        social=_clamp(new_social),
        professional=_clamp(new_professional),
        fulfillment=child_rep.fulfillment,
        criminal_record=child_rep.criminal_record,
    )


__all__ = [
    "DEFAULT_DYNASTIC_INHERITANCE_RATE",
    "blend_traits",
    "inherit_dynastic_wealth",
    "inherit_reputation",
]
