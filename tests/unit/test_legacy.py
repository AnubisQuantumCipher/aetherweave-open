"""LegacyAgent unit tests.

Validates:
  - The YAML catalog loads cleanly (canary against a malformed entry).
  - A constructed long-lived family-focused life earns 'The Steady Anchor'.
  - A short bold-risk life earns 'Brief Comet'.
  - Unknown criterion keys fail closed (don't auto-pass).

We hand-construct WorldStates instead of relying on full sim runs so the
predicates are exercised directly — the goal is to validate the DSL
mapping, not the engine's randomness.
"""
from __future__ import annotations

from aetherweave.agents.legacy import (
    LegacyAgent,
    Ribbon,
    load_ribbon_catalog,
)
from aetherweave.models import (
    Character,
    Event,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.models.career import CareerEvent, Occupation


def _bare_world(
    seed: int,
    birth_year: int = 1900,
    death_year: int | None = 1990,
    current_year: int | None = None,
) -> WorldState:
    """Minimal solo world. Caller mutates the protagonist for the scenario."""
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Subject",
        birth_year=birth_year,
        death_year=death_year,
        is_protagonist=True,
        traits=TraitVector(),
    )
    end = current_year if current_year is not None else (death_year or birth_year + 1)
    return WorldState(
        seed=seed,
        current_year=end,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _add_child(world: WorldState, child_id: str, birth_year: int) -> None:
    """Wire a parent->child edge with the kind='parent_child' marker so
    FamilyTree.from_graph (and living_children_of_protagonist) see it."""
    child = Character(
        id=child_id,
        name=f"Child {child_id}",
        birth_year=birth_year,
        is_protagonist=False,
        traits=TraitVector(),
    )
    world.characters[child_id] = child
    pid = world.protagonist_id
    rel = Relationship(
        from_id=pid,
        to_id=child_id,
        affection=80.0,
        trust=85.0,
        history=[{"kind": "parent_child", "year": birth_year}],
    )
    world.graph.edges[(pid, child_id)] = rel


def test_ribbon_catalog_loads() -> None:
    """Catalog must load with at least 20 ribbons (per task spec) and
    every entry must validate as a Ribbon."""
    catalog = load_ribbon_catalog()
    assert len(catalog) >= 20
    assert all(isinstance(r, Ribbon) for r in catalog)
    # IDs must be unique (loader enforces, but assert the contract anyway).
    ids = [r.id for r in catalog]
    assert len(ids) == len(set(ids))


def test_steady_anchor_earned_by_long_family_life() -> None:
    """80-year life, 3 children, 40 years of marriage, family top value
    => 'The Steady Anchor' (id=steady_anchor) must appear."""
    world = _bare_world(seed=42, birth_year=1900, death_year=1985)  # 85 years
    prot = world.protagonist()
    # Mark marriage at age 30, so 55 years of marriage by death.
    prot.values_alignment["marriage_year"] = float(1930)
    # Family is the top value.
    prot.values_alignment["family"] = 0.95
    prot.values_alignment["achievement"] = 0.3
    prot.values_alignment["freedom"] = 0.2
    prot.values_alignment["stability"] = 0.4
    # Three children.
    _add_child(world, "kid_a", 1932)
    _add_child(world, "kid_b", 1935)
    _add_child(world, "kid_c", 1939)

    earned = LegacyAgent().evaluate(world, peak_vitality=82.0)
    ids = {r.id for r in earned}
    assert "steady_anchor" in ids, f"expected steady_anchor in earned: {ids}"


def test_brief_comet_earned_by_short_bold_life() -> None:
    """28-year life with 2+ career milestones => 'Brief Comet'.

    Also asserts 'cut_short' picks up the same life — both ribbons are
    designed to coexist, and that's the intended behavior (one life can
    accumulate many ribbons)."""
    world = _bare_world(seed=7, birth_year=2000, death_year=2028)  # 28 years
    prot = world.protagonist()
    # Two career events (the spec only requires 2 for brief_comet).
    prot.career.history.extend(
        [
            CareerEvent(year=2022, kind="hire", title="First job"),
            CareerEvent(year=2026, kind="pivot", title="Switched fields"),
        ]
    )

    earned = LegacyAgent().evaluate(world, peak_vitality=60.0)
    ids = {r.id for r in earned}
    assert "brief_comet" in ids, f"expected brief_comet in earned: {ids}"
    # Bonus assertion: the very-young-death ribbon should ALSO land.
    assert "cut_short" in ids, f"expected cut_short to also fire: {ids}"


def test_unknown_criterion_fails_closed() -> None:
    """A ribbon with an unknown criterion key must never auto-pass.

    We synthesize a one-ribbon catalog in-memory via the loader path by
    bypassing the YAML — directly instantiating LegacyAgent with a
    handcrafted catalog isn't part of the public API, so we exercise the
    static helper instead."""
    rib = Ribbon(
        id="bogus",
        title="Bogus",
        description="Should never fire.",
        criteria={"nonexistent_criterion_min": 1},
    )
    world = _bare_world(seed=99, birth_year=1950, death_year=2030)
    prot = world.protagonist()
    assert LegacyAgent._ribbon_passes(world, prot, rib) is False


def test_freedom_first_earned_by_unmarried_risk_taker() -> None:
    """A 60-year unmarried, childless life with four+ risk-coded events
    earns 'Freedom First'. The criteria were re-anchored in the
    2026-06-02 balance pass away from `top_value: freedom` (unreachable
    — engine.py:146 only nudges values_alignment["family"]) onto
    reachable signals."""
    world = _bare_world(seed=11, birth_year=1900, death_year=1965)
    # No marriage_year set + no children registered =>
    # marriage_years_max:0 and children_max:0 both pass.
    # Four chaos-category events in the prot's lifetime => risk_events_min:4.
    world.event_log.extend(
        [
            Event(year=1930, category="chaos", title="Took a leap", description="."),
            Event(year=1940, category="chaos", title="Took another", description="."),
            Event(year=1950, category="chaos", title="And another", description="."),
            Event(year=1960, category="chaos", title="One more", description="."),
        ]
    )

    earned = LegacyAgent().evaluate(world, peak_vitality=70.0)
    ids = {r.id for r in earned}
    assert "freedom_first" in ids


def test_no_sentinel_attr_leaks_after_evaluate() -> None:
    """The peak_vitality sentinel attribute must be cleaned up so the
    Pydantic model stays well-formed across evaluations."""
    world = _bare_world(seed=3, birth_year=1900, death_year=1980)
    agent = LegacyAgent()
    agent.evaluate(world, peak_vitality=88.0)
    prot = world.protagonist()
    assert not hasattr(prot, "_legacy_peak_vitality")
    # And the prot still validates round-trip (no schema drift).
    Character.model_validate(prot.model_dump())


def test_risk_events_count_from_chaos_category() -> None:
    """Events in the chaos category in the protagonist's lifetime feed
    the risk_events_min criterion. We construct a quiet-risk-taker
    scenario and assert the ribbon lands."""
    world = _bare_world(seed=21, birth_year=1900, death_year=1975)  # 75 years
    prot = world.protagonist()
    # Three chaos events within lifetime.
    for y in (1925, 1940, 1960):
        ev = Event(
            year=y,
            category="chaos",
            title="A close call",
            description="Risky moment",
            tags=["chaos"],
        )
        world.event_log.append(ev)
    # Clean criminal record.
    prot.reputation.criminal_record = 0.0

    earned = LegacyAgent().evaluate(world, peak_vitality=70.0)
    ids = {r.id for r in earned}
    assert "quiet_risk_taker" in ids, f"expected quiet_risk_taker: {ids}"


def test_stranger_to_themselves_earned_by_self_deluded_life() -> None:
    """A full life (age >= 45) that ends with a wide self-image/truth gap
    (self_fog >= 0.25) earns 'A Stranger to Themselves'."""
    from aetherweave.agents.fog_of_self import compute_truth

    world = _bare_world(seed=8, birth_year=1900, death_year=1960)  # 60 years
    prot = world.protagonist()
    truth = compute_truth(prot)
    # Believe far better of themselves than the truth on every axis.
    prot.self_image = {a: min(1.0, t + 0.4) for a, t in truth.items()}

    earned = {r.id for r in LegacyAgent().evaluate(world, peak_vitality=70.0)}
    assert "stranger_to_themselves" in earned, earned
    # Mutually exclusive with the clear-eyed ribbon.
    assert "know_thyself" not in earned


def test_know_thyself_earned_by_clear_eyed_long_life() -> None:
    """A long life (age >= 60) whose self-image stayed faithful to the truth
    (self_fog <= 0.10) earns 'Know Thyself'."""
    from aetherweave.agents.fog_of_self import compute_truth

    world = _bare_world(seed=9, birth_year=1900, death_year=1975)  # 75 years
    prot = world.protagonist()
    # Self-image exactly matches the truth ledgers → fog 0.
    prot.self_image = dict(compute_truth(prot))

    earned = {r.id for r in LegacyAgent().evaluate(world, peak_vitality=70.0)}
    assert "know_thyself" in earned, earned
    assert "stranger_to_themselves" not in earned


def _world_with_npc_reads(reads_by_npc, *, death_year=1970):
    """Bare solo world + NPC->protagonist edges carrying given reads."""
    world = _bare_world(seed=13, birth_year=1900, death_year=death_year)
    for i, (read, conf, salience) in enumerate(reads_by_npc):
        nid = f"npc_{i}"
        world.characters[nid] = Character(
            id=nid, name=f"NPC {i}", birth_year=1900, is_protagonist=False,
            traits=TraitVector(),
        )
        rel = Relationship(from_id=nid, to_id=world.protagonist_id,
                           affection=30.0, salience=salience)
        rel.read = dict(read)
        rel.read_confidence = conf
        world.graph.upsert(rel)
    return world


def test_misunderstood_earned_when_room_misreads_widely() -> None:
    # Blank protagonist (truth ~0.5/0.55/0.5/0.0); the room reads them wildly
    # warm/safe → large consensus divergence.
    far = {"warmth": 0.95, "reliability": 0.95, "standing": 0.95, "danger": 0.05}
    world = _world_with_npc_reads([(far, 0.8, 8.0), (far, 0.7, 6.0)])
    earned = {r.id for r in LegacyAgent().evaluate(world, peak_vitality=70.0)}
    assert "misunderstood" in earned


def test_truly_known_earned_by_a_close_accurate_witness() -> None:
    from aetherweave.agents.npc_cognition import objective_character
    world = _bare_world(seed=14, birth_year=1900, death_year=1975)
    truth = objective_character(world.protagonist())
    # One witness who knows them well AND reads them accurately.
    nid = "knower"
    world.characters[nid] = Character(id=nid, name="Knower", birth_year=1900,
                                      is_protagonist=False, traits=TraitVector())
    rel = Relationship(from_id=nid, to_id=world.protagonist_id, salience=9.0)
    rel.read = dict(truth)
    rel.read_confidence = 0.85
    world.graph.upsert(rel)
    earned = {r.id for r in LegacyAgent().evaluate(world, peak_vitality=70.0)}
    assert "truly_known" in earned


def test_master_of_perception_earned_when_room_flatters() -> None:
    # The room reads the (blank, truth-neutral) protagonist NET favorably.
    flattering = {"warmth": 0.85, "reliability": 0.8, "standing": 0.85, "danger": 0.05}
    world = _world_with_npc_reads([(flattering, 0.7, 8.0), (flattering, 0.6, 7.0)],
                                  death_year=1960)
    earned = {r.id for r in LegacyAgent().evaluate(world, peak_vitality=70.0)}
    assert "master_of_perception" in earned
