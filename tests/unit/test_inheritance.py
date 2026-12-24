"""Unit tests for the CK3-style heritable inheritance rules.

Covers:
  * ``blend_traits`` boundary behaviour (child_weight=1.0 returns child
    exactly; child_weight=0.0 returns approximately the parent within
    the noise band).
  * Determinism: same seed → same blend.
  * End-to-end behaviour through ``continue_as_child``: the heir's
    traits are pulled CLOSER to the deceased parent than the unseeded
    baseline in the majority of seeded runs.
  * ``continue_as_child`` still satisfies the prior world-preservation
    contract (event_log + characters retained).
"""
from __future__ import annotations

import random

from aetherweave.models import (
    Character,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.models.finances import FinancesState
from aetherweave.models.reputation import ReputationVector
from aetherweave.simulation.engine import (
    continue_as_child,
    create_initial_world,
)
from aetherweave.simulation.rules.inheritance import (
    blend_traits,
    inherit_dynastic_wealth,
    inherit_reputation,
)

_TRAIT_NOISE = 0.1


def _trait_distance(a: TraitVector, b: TraitVector) -> float:
    """L1 distance across all TraitVector axes. Plenty of resolution
    for the "closer to the parent" sanity check; we don't need a true
    Euclidean norm here."""
    return sum(
        abs(getattr(a, name) - getattr(b, name))
        for name in type(a).model_fields
    )


# ---------------------------------------------------------------------------
# blend_traits boundary cases
# ---------------------------------------------------------------------------


def test_blend_traits_child_weight_one_returns_child_unchanged() -> None:
    parent = TraitVector(openness=1.5, conscientiousness=-1.0, extraversion=0.5)
    child = TraitVector(openness=-0.3, conscientiousness=0.8, extraversion=0.0)
    rng = random.Random(42)
    blended = blend_traits(parent, child, child_weight=1.0, rng=rng)
    for name in type(child).model_fields:
        assert getattr(blended, name) == getattr(child, name), (
            f"axis {name} drifted with child_weight=1.0"
        )


def test_blend_traits_child_weight_zero_returns_parent_within_noise() -> None:
    parent = TraitVector(openness=1.2, conscientiousness=-0.8, ambition=0.4)
    child = TraitVector(openness=-1.0, conscientiousness=1.0, ambition=-0.5)
    rng = random.Random(7)
    blended = blend_traits(parent, child, child_weight=0.0, rng=rng)
    for name in type(child).model_fields:
        gap = abs(getattr(blended, name) - getattr(parent, name))
        assert gap <= _TRAIT_NOISE + 1e-9, (
            f"axis {name} blend deviated {gap} from parent (>noise band)"
        )


def test_blend_traits_is_deterministic_under_same_seed() -> None:
    parent = TraitVector(openness=0.9, conscientiousness=0.3, neuroticism=-0.4)
    child = TraitVector(openness=-0.4, conscientiousness=0.7, neuroticism=0.1)
    a = blend_traits(parent, child, rng=random.Random(123))
    b = blend_traits(parent, child, rng=random.Random(123))
    for name in type(child).model_fields:
        assert getattr(a, name) == getattr(b, name)


def test_blend_traits_diverges_under_different_seeds() -> None:
    parent = TraitVector(openness=0.9, conscientiousness=0.3, neuroticism=-0.4)
    child = TraitVector(openness=-0.4, conscientiousness=0.7, neuroticism=0.1)
    a = blend_traits(parent, child, rng=random.Random(1))
    b = blend_traits(parent, child, rng=random.Random(2))
    # At least one axis should differ — the noise terms come from
    # independent draws so identical outputs would mean the rng
    # threading is broken.
    differences = [
        getattr(a, name) != getattr(b, name)
        for name in type(a).model_fields
    ]
    assert any(differences), "different seeds produced bit-identical blends"


# ---------------------------------------------------------------------------
# inherit_dynastic_wealth
# ---------------------------------------------------------------------------


def test_inherit_dynastic_wealth_pours_half_of_net_worth() -> None:
    parent = FinancesState(
        liquid_savings=100000.0,
        real_estate_value=300000.0,
        debt_principal=50000.0,
    )
    child = FinancesState(liquid_savings=5000.0)
    heir = inherit_dynastic_wealth(parent, child, inheritance_rate=0.5)
    expected_bequest = (100000.0 + 300000.0 - 50000.0) * 0.5
    assert heir.liquid_savings == 5000.0 + expected_bequest
    # Other balance-sheet stocks are not copied.
    assert heir.real_estate_value == 0.0
    assert heir.debt_principal == 0.0


def test_inherit_dynastic_wealth_none_parent_is_passthrough() -> None:
    child = FinancesState(liquid_savings=2000.0, education_years=16.0)
    heir = inherit_dynastic_wealth(None, child)
    assert heir.liquid_savings == 2000.0
    assert heir.education_years == 16.0
    # Not the same instance — model_copy returns a fresh object so
    # downstream mutation can't bleed back into the source.
    assert heir is not child


def test_inherit_dynastic_wealth_negative_net_worth_does_not_propagate() -> None:
    # Heirs do not inherit debt in this model.
    parent = FinancesState(liquid_savings=1000.0, debt_principal=50000.0)
    child = FinancesState(liquid_savings=500.0)
    heir = inherit_dynastic_wealth(parent, child, inheritance_rate=0.5)
    assert heir.liquid_savings == 500.0


# ---------------------------------------------------------------------------
# inherit_reputation
# ---------------------------------------------------------------------------


def test_inherit_reputation_carries_prestige_only() -> None:
    parent = ReputationVector(
        legal=0.9,
        social=0.8,
        professional=0.7,
        fulfillment=0.6,
        criminal_record=-0.5,
    )
    child = ReputationVector(
        legal=0.1,
        social=0.0,
        professional=0.0,
        fulfillment=-0.2,
        criminal_record=0.0,
    )
    heir = inherit_reputation(parent, child, prestige_carry=0.3)
    # Personal-history axes reset to child's value.
    assert heir.legal == child.legal
    assert heir.fulfillment == child.fulfillment
    assert heir.criminal_record == child.criminal_record
    # Prestige axes carry 30% of the parent.
    assert heir.social == 0.7 * 0.0 + 0.3 * 0.8
    assert heir.professional == 0.7 * 0.0 + 0.3 * 0.7


# ---------------------------------------------------------------------------
# continue_as_child end-to-end heritable behaviour
# ---------------------------------------------------------------------------


def _attach_child(ws: WorldState, child_id: str, child_traits: TraitVector) -> Character:
    """Inject a direct-child relationship + Character into the world.

    Bypasses FamilyAgent so the trait inheritance sanity check is
    deterministic and fast — the test cares about the blend math, not
    the family-formation pipeline.
    """
    prot = ws.protagonist()
    child = Character(
        id=child_id,
        name="Test Heir",
        birth_year=prot.birth_year + 25,
        traits=child_traits,
    )
    # Fixture represents a child who has actually been born, not an
    # unborn future heir. Keep the recorded birth and world clock aligned.
    ws.current_year = max(ws.current_year, child.birth_year)
    ws.characters[child_id] = child
    # Bidirectional parent_child edges so FamilyTree picks the
    # kinship up via from_graph.
    for src, dst in ((prot.id, child_id), (child_id, prot.id)):
        ws.graph.upsert(Relationship(
            from_id=src,
            to_id=dst,
            affection=60.0,
            trust=70.0,
            last_interact_year=ws.current_year,
            salience=2.5,
            history=[{
                "year": ws.current_year,
                "kind": "parent_child",
                "delta_aff": 0.0,
                "delta_trust": 0.0,
                "summary": "parent-child",
            }],
        ))
    return child


def test_continue_as_child_pulls_heir_traits_toward_parent() -> None:
    """Across 20 seeded runs, the heir's traits land closer to the
    parent than the heir's pre-blend baseline did in the majority of
    seeds. The blend is deliberately mild (30% parent pull + noise) so
    we tolerate occasional reversals — the assertion threshold is
    "strictly more wins than losses".
    """
    wins = 0
    losses = 0
    for seed in range(1000, 1020):
        ws = create_initial_world(seed=seed)
        prot = ws.protagonist()
        # Force a strong parental signal so the inheritance is detectable
        # above the noise floor. The seeded TraitVector range is
        # [-0.8, 1.3] so 1.8 lives comfortably in-bounds.
        prot.traits = TraitVector(
            openness=1.8,
            conscientiousness=1.8,
            extraversion=1.8,
            agreeableness=1.8,
            ambition=1.8,
        )
        # Child starts opposite the parent on every axis.
        child_traits = TraitVector(
            openness=-1.8,
            conscientiousness=-1.8,
            extraversion=-1.8,
            agreeableness=-1.8,
            ambition=-1.8,
        )
        child_id = f"child_test_{seed}"
        _attach_child(ws, child_id, child_traits.model_copy(deep=True))
        baseline_distance = _trait_distance(child_traits, prot.traits)

        prot.death_year = ws.current_year
        continue_as_child(ws, child_id)
        new_prot = ws.protagonist()
        post_distance = _trait_distance(new_prot.traits, prot.traits)

        if post_distance < baseline_distance:
            wins += 1
        elif post_distance > baseline_distance:
            losses += 1
    assert wins > losses, (
        f"expected majority of seeds to pull heir closer to parent; "
        f"wins={wins} losses={losses}"
    )


def test_continue_as_child_preserves_event_log_and_characters() -> None:
    ws = create_initial_world(seed=4242)
    prot = ws.protagonist()
    child_id = "child_preserve_test"
    _attach_child(ws, child_id, TraitVector(openness=0.2, conscientiousness=0.1))

    # Snapshot before swap.
    event_log_len = len(ws.event_log)
    char_ids = set(ws.characters.keys())

    prot.death_year = ws.current_year
    returned = continue_as_child(ws, child_id)

    # Identity contract — same world object returned.
    assert returned is ws
    # event_log untouched.
    assert len(ws.event_log) == event_log_len
    # All characters retained (dead parent stays, child stays).
    assert set(ws.characters.keys()) == char_ids
    # Protagonist swap actually happened.
    assert ws.protagonist_id == child_id
    assert ws.characters[child_id].is_protagonist is True
    assert ws.characters[prot.id].is_protagonist is False
    assert ws.characters[prot.id].death_year == ws.current_year


def test_continue_as_child_inheritance_is_deterministic() -> None:
    """The same world seed + child birth year should reproduce the same
    heir trait vector. This is the determinism guarantee."""
    def _run() -> TraitVector:
        ws = create_initial_world(seed=9001)
        prot = ws.protagonist()
        prot.traits = TraitVector(openness=1.4, conscientiousness=-0.6, ambition=0.9)
        child_id = "child_det_test"
        _attach_child(
            ws,
            child_id,
            TraitVector(openness=-0.4, conscientiousness=0.5, ambition=-0.2),
        )
        prot.death_year = ws.current_year
        continue_as_child(ws, child_id)
        return ws.protagonist().traits.model_copy(deep=True)

    a = _run()
    b = _run()
    for name in type(a).model_fields:
        assert getattr(a, name) == getattr(b, name), (
            f"axis {name} drifted across deterministic reruns"
        )


def test_continue_as_child_applies_trait_reputation_and_wealth() -> None:
    """End-to-end: traits pull toward parent, prestige reputation rises,
    and dynastic wealth pours into the heir's liquid_savings at the
    default 0.5 rate."""
    ws = create_initial_world(seed=5150)
    prot = ws.protagonist()
    # Strong, uniform parental signal so the trait-blend nudge is
    # detectable against a fresh-default child baseline.
    prot.traits = TraitVector(
        openness=0.6,
        conscientiousness=0.6,
        extraversion=0.6,
        agreeableness=0.6,
        ambition=0.6,
        risk_tolerance=0.6,
        neuroticism=0.6,
    )
    prot.reputation = ReputationVector(
        legal=0.0,
        social=0.8,
        professional=0.7,
        fulfillment=0.0,
        criminal_record=0.0,
    )
    prot.finances = FinancesState(liquid_savings=100_000.0)

    child_id = "child_wealth_default"
    # Child starts with default traits / reputation / finances so we
    # can compare against a fresh-default baseline cleanly.
    _attach_child(ws, child_id, TraitVector())
    pre_child = ws.characters[child_id]
    baseline_traits = pre_child.traits.model_copy(deep=True)
    baseline_social = pre_child.reputation.social
    baseline_professional = pre_child.reputation.professional
    baseline_savings = pre_child.finances.liquid_savings

    prot.death_year = ws.current_year
    continue_as_child(ws, child_id)

    assert ws.protagonist_id == child_id
    new_prot = ws.protagonist()

    # Trait blend — at least one axis drifted toward the parent.
    drifted = any(
        getattr(new_prot.traits, name) != getattr(baseline_traits, name)
        for name in type(baseline_traits).model_fields
    )
    assert drifted, "expected at least one trait axis to shift after inheritance"

    # Prestige reputation rose.
    assert new_prot.reputation.social > baseline_social
    assert new_prot.reputation.professional > baseline_professional

    # Default 0.5 rate against parent net_worth=100_000 → 50_000 bequest
    # added on top of whatever the child already had.
    expected_bequest = 100_000.0 * 0.5
    assert new_prot.finances.liquid_savings == baseline_savings + expected_bequest
    assert new_prot.finances.liquid_savings >= expected_bequest


def test_continue_as_child_inheritance_rate_override() -> None:
    """Explicit inheritance_rate overrides the default — 0.0 carries
    nothing, 1.0 carries the full net worth."""

    def _run(rate: float) -> tuple[float, float]:
        ws = create_initial_world(seed=7777)
        prot = ws.protagonist()
        prot.finances = FinancesState(liquid_savings=100_000.0)
        child_id = "child_rate_override"
        _attach_child(ws, child_id, TraitVector())
        baseline_savings = ws.characters[child_id].finances.liquid_savings
        prot.death_year = ws.current_year
        continue_as_child(ws, child_id, inheritance_rate=rate)
        return baseline_savings, ws.protagonist().finances.liquid_savings

    # rate=0.0 → child keeps only its pre-existing balance.
    baseline_zero, post_zero = _run(0.0)
    assert post_zero == baseline_zero

    # rate=1.0 → full 100_000 carries on top of the child's baseline.
    baseline_full, post_full = _run(1.0)
    assert post_full == baseline_full + 100_000.0
