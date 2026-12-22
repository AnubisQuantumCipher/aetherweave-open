"""Unit tests for the Quality-Based Storylet engine (F1 / Fallen London)."""
from __future__ import annotations

from aetherweave.simulation.events import EventCurator, EventTemplate, load_event_catalog
from aetherweave.models import Character, TraitVector, WorldState


def _world(seed=1, year=2025, **trait_kw):
    prot = Character(id="p", name="P", birth_year=1990, is_protagonist=True,
                     traits=TraitVector(**trait_kw))
    return WorldState(seed=seed, current_year=year, protagonist_id="p", characters={"p": prot})


# ---------------------------------------------------------------------- #
# Schema + backward compatibility                                        #
# ---------------------------------------------------------------------- #


def test_catalog_loads_with_qbn_fields() -> None:
    cat = load_event_catalog()
    # The v0.5.2 catalog has 68 entries after removing the fictional birth.
    assert len(cat) >= 68
    assert not any(t.id == "mid_first_child" for t in cat)
    # Every existing template has empty QBN fields by default (no YAML break).
    non_storylet = [t for t in cat if "storylet" not in t.tags]
    for t in non_storylet:
        assert t.quality_gates == {}
        assert t.grants_qualities == {}
        assert t.arc == ""


def test_underworld_arc_present() -> None:
    cat = load_event_catalog()
    arc = sorted((t.id for t in cat if t.arc == "underworld_ladder"))
    assert arc == ["storylet_first_hustle", "storylet_known_face", "storylet_the_offer"]


# ---------------------------------------------------------------------- #
# Gate logic                                                             #
# ---------------------------------------------------------------------- #


def test_quality_gates_pass_fail_closed() -> None:
    tpl = EventTemplate(
        id="t", category="chaos", title="x", description="x",
        age_min=0, age_max=99, valence=0.0, quality_gates={"street_cred": 2},
    )
    assert tpl.quality_gates_pass({"street_cred": 2}) is True
    assert tpl.quality_gates_pass({"street_cred": 3}) is True
    assert tpl.quality_gates_pass({"street_cred": 1}) is False
    assert tpl.quality_gates_pass({}) is False  # missing quality reads as 0


def test_eligible_respects_quality_gate() -> None:
    w = _world(risk_tolerance=1.5)
    cur = EventCurator()
    age = 40
    # known_face gates on street_cred>=1; without it, not eligible.
    elig_ids = {t.id for t in cur._eligible(w, age)}
    assert "storylet_known_face" not in elig_ids
    # Grant the quality → it becomes eligible.
    w.protagonist().qualities = {"street_cred": 1}
    elig_ids2 = {t.id for t in cur._eligible(w, age)}
    assert "storylet_known_face" in elig_ids2


# ---------------------------------------------------------------------- #
# Grants                                                                 #
# ---------------------------------------------------------------------- #


def test_apply_grants_is_additive() -> None:
    w = _world()
    cur = EventCurator()
    tpl = next(t for t in load_event_catalog() if t.id == "storylet_known_face")
    w.protagonist().qualities = {"street_cred": 1}
    cur._apply_grants(w, tpl)  # grants street_cred+1, connected+1
    assert w.protagonist().qualities == {"street_cred": 2, "connected": 1}


def test_arc_advances_rung_by_rung() -> None:
    """First hustle (trait-gated) → known face (street_cred) → the offer
    (connected+street_cred>=2). Firing the first eligible rung each year
    climbs the ladder to 'made'."""
    w = _world(risk_tolerance=1.5)
    cur = EventCurator()
    for yr in range(2020, 2060):
        w.current_year = yr
        age = yr - 1990
        # Fire every eligible rung this year — progressive gating opens
        # higher rungs as the granted qualities accumulate.
        for tpl in cur._eligible(w, age):
            if tpl.arc == "underworld_ladder":
                cur._apply_grants(w, tpl)
        if w.protagonist().qualities.get("made", 0) >= 1:
            break
    assert w.protagonist().qualities.get("made", 0) >= 1
    assert w.protagonist().qualities.get("street_cred", 0) >= 2
    assert w.protagonist().qualities.get("connected", 0) >= 1


def test_low_risk_protagonist_cannot_start_the_arc() -> None:
    """The first rung is trait-gated on risk_tolerance>=0.4; a cautious
    protagonist never enters the underworld."""
    w = _world(risk_tolerance=-1.0)
    cur = EventCurator()
    starters = [t for t in cur._eligible(w, 30) if t.id == "storylet_first_hustle"]
    assert starters == []


# ---------------------------------------------------------------------- #
# Operators                                                              #
# ---------------------------------------------------------------------- #


def test_quality_operators() -> None:
    from aetherweave.agents.legacy import _OPERATORS
    w = _world()
    prot = w.protagonist()
    prot.qualities = {"made": 1, "street_cred": 3, "connected": 1}
    assert _OPERATORS["has_quality"](w, prot, "made") is True
    assert _OPERATORS["has_quality"](w, prot, "reformed") is False
    assert _OPERATORS["quality_count_min"](w, prot, 3) is True
    assert _OPERATORS["quality_count_min"](w, prot, 4) is False


def test_both_selection_paths_grant_once_and_unlock_next_storylet() -> None:
    from aetherweave.agents.events_curator import EventCuratorAgent
    from aetherweave.simulation.events import load_event_catalog
    templates = {t.id: t for t in load_event_catalog()}

    class ForcedPick:
        def random(self):
            return 0.0
        def choices(self, eligible, **kwargs):
            return [next(t for t in eligible if t.id == self.wanted)]

    for bias in ({}, {"intensity_bias": 1.0, "valence_bias": 0.6}):
        world = _world(risk_tolerance=1.5)
        world.storyteller_bias = bias
        agent = EventCuratorAgent()
        rng = ForcedPick()
        for event_id in ("storylet_first_hustle", "storylet_known_face", "storylet_the_offer"):
            before = dict(world.protagonist().qualities)
            rng.wanted = event_id
            events = agent.tick(world, world.current_year, lambda _: rng)
            assert len(events) == 1
            assert events[0].title == templates[event_id].title
            expected = dict(before)
            for key, delta in templates[event_id].grants_qualities.items():
                expected[key] = expected.get(key, 0) + delta
            assert world.protagonist().qualities == expected
            world = WorldState.model_validate_json(world.model_dump_json())
            agent = EventCuratorAgent()
        assert world.protagonist().qualities["made"] >= 1
