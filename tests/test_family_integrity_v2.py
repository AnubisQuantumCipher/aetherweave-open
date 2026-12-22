"""Regression cases for corrected family semantics and replay isolation."""
import random

import pytest

from aetherweave.agents.children_growth_agent import ChildrenGrowthAgent
from aetherweave.agents.family import FamilyAgent, known_union_partners
from aetherweave.agents.npc_background_agent import NpcBackgroundAgent
from aetherweave.models import Character, Relationship, TraitVector
from aetherweave.simulation.engine import create_initial_world
from aetherweave.utils.rng import make_rng


def world_v(version):
    world = create_initial_world(42)
    world.schema_version = version
    world.current_year = 2025
    return world


def romantic_pair(world):
    p = world.protagonist()
    f = next(c for c in world.characters.values() if c.id.startswith("friend_"))
    for src, dst in [(p.id, f.id), (f.id, p.id)]:
        world.graph.upsert(Relationship(
            from_id=src, to_id=dst, affection=80., trust=80.,
            last_interact_year=2025, salience=2.5,
            history=[{"year": 2020, "kind": "romantic_start", "delta_aff": 0.,
                      "delta_trust": 0., "summary": "test"}]))
    return p, f


def test_known_spouse_reciprocal_markers_and_no_anonymous_npc_union():
    w = world_v(2)
    p, f = romantic_pair(w)
    event = FamilyAgent()._maybe_marriage(w, 2025, 30, random.Random(1))
    assert event and set(event.involved) == {p.id, f.id}
    assert p.values_alignment["marriage_year"] == f.values_alignment["marriage_year"] == 2025
    assert known_union_partners(w, f.id) == {p.id}
    agent = NpcBackgroundAgent()
    for year in range(2025, 2040):
        w.current_year = year
        agent.tick(w, year, lambda category: make_rng(w.seed, year, category))
    assert "npc_partner_hash" not in f.values_alignment
    assert f.values_alignment["marriage_year"] == 2025
    assert not any(c.id.startswith("npc_child_") and c.id.endswith(f.id) for c in w.characters.values())


def test_already_married_or_dead_partner_cannot_marry_player():
    w = world_v(2)
    p, f = romantic_pair(w)
    f.values_alignment["marriage_year"] = 2020.
    f.values_alignment["npc_partner_hash"] = 12.
    assert FamilyAgent()._maybe_marriage(w, 2025, 30, random.Random(1)) is None
    f.values_alignment.pop("marriage_year")
    f.values_alignment.pop("npc_partner_hash")
    f.death_year = 2024
    assert FamilyAgent()._maybe_marriage(w, 2025, 30, random.Random(1)) is None
    assert "marriage_year" not in p.values_alignment


def test_legacy_one_sided_union_is_not_rewritten_or_given_second_spouse():
    w = world_v(1)
    p, f = romantic_pair(w)
    assert FamilyAgent()._maybe_marriage(w, 2025, 30, random.Random(1))
    assert "marriage_year" not in f.values_alignment
    # Upgrade policy at commit: preserve recorded relationship, no anonymous marriage.
    w.schema_version = 2
    before = w.graph.get(f.id, p.id).model_dump_json()
    NpcBackgroundAgent().tick(w, 2026, lambda cat: make_rng(w.seed, 2026, cat))
    assert "npc_partner_hash" not in f.values_alignment
    assert w.graph.get(f.id, p.id).model_dump_json() == before


@pytest.mark.parametrize("version", [1, 2])
def test_deceased_child_milestone_policy(version):
    w = world_v(version)
    p = w.protagonist()
    c = Character(id="testchild", name="Test child", birth_year=2020, death_year=2021)
    w.characters[c.id] = c
    w.graph.upsert(Relationship(from_id=p.id, to_id=c.id, affection=80., trust=80.,
                               last_interact_year=2020, salience=2.,
                               history=[{"year": 2020, "kind": "parent_child",
                                         "delta_aff": 0., "delta_trust": 0., "summary": "test"}]))
    events = ChildrenGrowthAgent().tick(w, 2025, lambda _: random.Random(1))
    if version == 2:
        assert not events and c.id not in p.child_milestones_seen
    else:
        assert any(e.title == "Test child turned 5" for e in events)


@pytest.mark.parametrize("version", [1, 2])
def test_parent_death_is_truthful_no_phantom_inheritance(version):
    w = world_v(version)
    p = w.protagonist()
    m = w.characters[f"mother_of_{p.id}"]
    m.birth_year = 1800
    m.finances.liquid_savings = 10000
    before = p.finances.model_dump_json()
    ev = next(e for e in FamilyAgent()._tick_npc_mortality(w, 2025, random.Random(1))
              if m.id in e.involved)
    assert "parent_death" in ev.tags
    assert p.finances.model_dump_json() == before
    if version == 2:
        assert "inheritance" not in ev.tags and "wealth_proxy" not in p.values_alignment
        assert "inheritance" not in ev.description.lower()
    else:
        assert "inheritance" in ev.tags and p.values_alignment["wealth_proxy"] == 0.55


def test_heritability_requires_seeded_stream():
    a, b = TraitVector(), TraitVector(openness=0.1)
    with pytest.raises(TypeError):
        a.heritability_blend(b)
    assert a.heritability_blend(b, rng=random.Random(3)) == a.heritability_blend(b, rng=random.Random(3))


def test_newly_recorded_graph_parent_death_after_succession_is_recognized():
    w = world_v(2)
    p = w.protagonist()
    parent = Character(id="ordinary_generation_parent", name="Earlier Player", birth_year=1800)
    parent.finances.liquid_savings = 10000
    w.characters[parent.id] = parent
    w.graph.upsert(Relationship(from_id=parent.id, to_id=p.id, affection=80., trust=80.,
                               last_interact_year=2000, salience=3.,
                               history=[{"year": p.birth_year, "kind": "parent_child"}]))
    events = FamilyAgent()._tick_npc_mortality(w, 2025, random.Random(1))
    ev = next(e for e in events if parent.id in e.involved)
    assert "parent_death" in ev.tags and "inheritance" not in ev.tags
    assert p.finances.net_worth == 0


def test_graph_romance_prevents_anonymous_npc_marriage_before_player_wedding(monkeypatch):
    w = world_v(2)
    p, f = romantic_pair(w)
    # Guarantee an anonymous marriage roll would succeed if eligibility isn't enforced.
    import aetherweave.agents.npc_background_agent as npc_module
    monkeypatch.setattr(npc_module, "_NPC_MARRIAGE_ANNUAL_PROB", 1.0)
    NpcBackgroundAgent().tick(w, w.current_year, lambda cat: make_rng(w.seed, w.current_year, cat))
    assert "marriage_year" not in f.values_alignment
    assert "npc_partner_hash" not in f.values_alignment
    assert known_union_partners(w, f.id) == {p.id}
