"""Phase 1 OCEAN expansion: Big Five axes + to_ocean_unit projection."""
from __future__ import annotations

from aetherweave.models import TraitVector


def test_big_five_defaults_are_zero():
    t = TraitVector()
    assert t.openness == 0.0
    assert t.conscientiousness == 0.0
    assert t.extraversion == 0.0
    assert t.agreeableness == 0.0
    assert t.neuroticism == 0.0


def test_to_ocean_unit_maps_minus_one_to_zero():
    t = TraitVector(
        openness=-1.0,
        conscientiousness=-1.0,
        extraversion=-1.0,
        agreeableness=-1.0,
        neuroticism=-1.0,
    )
    assert t.to_ocean_unit() == (0.0, 0.0, 0.0, 0.0, 0.0)


def test_to_ocean_unit_maps_plus_one_to_one():
    t = TraitVector(
        openness=1.0,
        conscientiousness=1.0,
        extraversion=1.0,
        agreeableness=1.0,
        neuroticism=1.0,
    )
    assert t.to_ocean_unit() == (1.0, 1.0, 1.0, 1.0, 1.0)


def test_to_ocean_unit_maps_zero_to_half():
    t = TraitVector()
    o, c, e, a, n = t.to_ocean_unit()
    assert o == 0.5
    assert c == 0.5
    assert e == 0.5
    assert a == 0.5
    assert n == 0.5


def test_to_ocean_unit_clamps_above_one():
    t = TraitVector(openness=2.0, conscientiousness=1.5, extraversion=1.7)
    o, c, e, _a, _n = t.to_ocean_unit()
    assert o == 1.0
    assert c == 1.0
    assert e == 1.0


def test_to_ocean_unit_clamps_below_zero():
    t = TraitVector(openness=-2.0, conscientiousness=-1.5, neuroticism=-1.7)
    o, c, _e, _a, n = t.to_ocean_unit()
    assert o == 0.0
    assert c == 0.0
    assert n == 0.0


def test_to_ocean_unit_returns_five_tuple_in_ocean_order():
    t = TraitVector(
        openness=-1.0,
        conscientiousness=-0.5,
        extraversion=0.0,
        agreeableness=0.5,
        neuroticism=1.0,
    )
    result = t.to_ocean_unit()
    assert isinstance(result, tuple)
    assert len(result) == 5
    assert result == (0.0, 0.25, 0.5, 0.75, 1.0)


def test_risk_tolerance_still_readable_and_writable():
    t = TraitVector(risk_tolerance=0.7)
    assert t.risk_tolerance == 0.7
    t.risk_tolerance = -0.3
    assert t.risk_tolerance == -0.3


def test_to_ocean_unit_excludes_custom_axes():
    t = TraitVector(
        openness=1.0,
        ambition=2.0,
        risk_tolerance=2.0,
        traditionalism=-2.0,
        curiosity=2.0,
    )
    result = t.to_ocean_unit()
    assert len(result) == 5
    assert result[0] == 1.0
