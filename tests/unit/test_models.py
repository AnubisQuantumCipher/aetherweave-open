"""Phase 1 model smoke + basic behavior tests."""
from __future__ import annotations

import random

from aetherweave.models import (
    Character,
    HealthState,
    RelationshipGraph,
    TraitVector,
    WorldState,
)


def test_trait_vector_drift_and_heritability():
    t = TraitVector(openness=0.8, conscientiousness=1.1, risk_tolerance=-0.4)
    drifted = t.drift_from_experience([{"valence": 0.8, "tags": ["achievement", "career"]}], intensity=2.0)
    assert drifted.conscientiousness > t.conscientiousness

    child = t.heritability_blend(TraitVector(openness=0.1, conscientiousness=0.2), mutation=0.05, rng=random.Random(42))
    assert -2.0 <= child.openness <= 2.0


def test_health_apply_year_compounds():
    h = HealthState(vitality=78.0, stress_load=0.35)
    h2 = h.apply_year(age=48, lifestyle=0.6, support=0.4, rng_factor=0.0)
    assert h2.vitality < h.vitality or h2.stress_load < h.stress_load  # net movement expected


def test_relationship_graph_gossip_and_decay():
    g = RelationshipGraph()
    g.update_from_event("p", "s", 2020, "help", 12.0, 8.0, "Helped through crisis")
    rel = g.get("p", "s")
    assert rel is not None and rel.affection > 10

    affected = g.propagate_gossip("p", "big event", 0.7)
    assert isinstance(affected, list)


def test_world_state_protagonist_roundtrip():
    p = Character(id="prot", name="Alex Rivera", birth_year=1990, is_protagonist=True)
    ws = WorldState(seed=42, current_year=2025, protagonist_id="prot", characters={"prot": p})
    assert ws.protagonist().name == "Alex Rivera"

    dumped = ws.model_dump(mode="json")
    reloaded = WorldState.model_validate(dumped)
    assert reloaded.current_year == 2025