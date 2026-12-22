"""Relationship, RelationshipGraph (directed multigraph with history + gossip)."""
from __future__ import annotations

import math
import random
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Relationship(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    from_id: str
    to_id: str
    affection: float = Field(default=0.0, ge=-100.0, le=100.0)
    trust: float = Field(default=40.0, ge=0.0, le=100.0)
    conflict: float = Field(default=0.0, ge=0.0, le=100.0)
    romance: float = Field(default=0.0, ge=-100.0, le=100.0)
    respect: float = Field(default=0.0, ge=-100.0, le=100.0)
    last_interact_year: int = 0
    history: list[dict[str, Any]] = Field(default_factory=list)  # [{year, kind, delta_aff, delta_trust, summary}]
    salience: float = Field(default=1.0, ge=0.0, le=10.0)
    # Generative-NPC cognition — on an NPC->protagonist edge this is the
    # NPC's MODEL of who the protagonist IS (their "read"): a biased
    # projection of the protagonist's observable truth (deeds, record,
    # standing) through this NPC's limited vantage and their own traits.
    # Distinct from the affect scalars above — those are how the NPC FEELS
    # about you; ``read`` is what they BELIEVE you ARE, and it can be wrong.
    # Axes in [0,1]: warmth (kind), reliability (trustworthy), standing
    # (impressive), danger (threatening). Only NpcCognitionAgent writes it;
    # empty until the protagonist becomes salient enough to form a read.
    read: dict[str, float] = Field(default_factory=dict)
    # How much witnessed evidence backs the read [0,1]. Low-confidence reads
    # drift fast and gossip weakly; high-confidence reads are sticky.
    read_confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    def decay_if_neglected(self, current_year: int, base_rate: float = 0.6) -> None:
        years = max(0, current_year - self.last_interact_year)
        if years > 2:
            factor = base_rate ** (years - 2)
            self.affection *= factor
            self.trust = max(5.0, self.trust * (0.7 + 0.3 * factor))


def apply_decay_without_interaction(
    rel: Relationship, current_year: int, lambda_per_year: float = 0.05
) -> Relationship:
    """Return a new Relationship with each dimension exponentially decayed.

    Idle years are ``max(0, current_year - last_interact_year - 1)`` — a one-year
    grace period before decay begins. Decay factor is ``exp(-lambda * idle)`` and
    is applied to affection, trust, romance, respect, and salience.
    """
    idle = max(0, current_year - rel.last_interact_year - 1)
    factor = math.exp(-lambda_per_year * idle)
    return rel.model_copy(
        update={
            "affection": rel.affection * factor,
            "trust": rel.trust * factor,
            "romance": rel.romance * factor,
            "respect": rel.respect * factor,
            "salience": rel.salience * factor,
        }
    )


def count_dunbar_layers(graph: "RelationshipGraph", prot_id: str) -> dict[str, int]:
    """Count protagonist's outgoing ties bucketed into Dunbar layers.

    Layers (cumulative caps, by descending rank score):
      * ``support_clique``       — top 5
      * ``sympathy_group``       — top 15
      * ``active_network``       — top 50
      * ``wider_acquaintances``  — top 150

    Rank score is ``salience + (affection + respect) / 200`` so salience leads
    and the affection/respect blend tie-breaks. Each layer count is capped at
    its layer size; counts are *not* nested.
    """
    edges = [rel for (src, _), rel in graph.edges.items() if src == prot_id]
    edges.sort(key=lambda r: (r.salience + (r.affection + r.respect) / 200.0), reverse=True)
    total = len(edges)
    return {
        "support_clique": min(total, 5),
        "sympathy_group": min(max(total - 5, 0), 15 - 5),
        "active_network": min(max(total - 15, 0), 50 - 15),
        "wider_acquaintances": min(max(total - 50, 0), 150 - 50),
    }


class RelationshipGraph(BaseModel):
    """Directed graph. Edges are the source of truth for social reality.

    JSON round-trip: pydantic serializes tuple keys via a comma-joined
    string form, but its strict validator refuses to parse them back
    without help. The before-validator below coerces ``"a,b"`` (and
    ``"a|b"`` — supported for forward-compat with any future explicit
    pipe form) string keys back to ``("a", "b")`` tuples so a saved
    life loads cleanly via ``WorldState.model_validate``. We rely on
    the convention (and on the loader's heuristic split) that
    character IDs never contain ``,`` or ``|``.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    edges: dict[tuple[str, str], Relationship] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _coerce_edge_keys(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        raw_edges = data.get("edges")
        if not isinstance(raw_edges, dict):
            return data
        coerced: dict[Any, Any] = {}
        for key, value in raw_edges.items():
            if isinstance(key, tuple) and len(key) == 2:
                coerced[key] = value
                continue
            if isinstance(key, str):
                # Prefer pipe (current format); fall back to comma for legacy.
                if "|" in key:
                    parts = key.split("|", 1)
                elif "," in key:
                    parts = key.split(",", 1)
                else:
                    # Unparseable key — surface it as-is so strict validation
                    # raises a clear error rather than silently dropping.
                    coerced[key] = value
                    continue
                coerced[(parts[0], parts[1])] = value
                continue
            coerced[key] = value
        return {**data, "edges": coerced}

    def get(self, from_id: str, to_id: str) -> Relationship | None:
        return self.edges.get((from_id, to_id))

    def upsert(self, rel: Relationship) -> None:
        self.edges[(rel.from_id, rel.to_id)] = rel

    def update_from_event(self, from_id: str, to_id: str, year: int, kind: str, delta_aff: float, delta_trust: float, summary: str) -> Relationship:
        key = (from_id, to_id)
        rel = self.edges.get(key) or Relationship(from_id=from_id, to_id=to_id)
        rel.affection = max(-100.0, min(100.0, rel.affection + delta_aff))
        rel.trust = max(0.0, min(100.0, rel.trust + delta_trust))
        rel.last_interact_year = year
        rel.history.append({"year": year, "kind": kind, "delta_aff": delta_aff, "delta_trust": delta_trust, "summary": summary})
        rel.salience = min(10.0, rel.salience + 0.8)
        self.edges[key] = rel
        return rel

    def tick(self, current_year: int, rng: random.Random) -> None:
        """Per-year relationship maintenance.

        Iterates every edge: decays neglected ones, then with low probability
        injects a small spontaneous interaction (refreshes last_interact_year,
        nudges affection/trust + salience). Pure on the edges (mutates in
        place); deterministic given rng.
        """
        for rel in self.edges.values():
            rel.decay_if_neglected(current_year)
            if rng.random() < 0.15:
                rel.last_interact_year = current_year
                rel.affection = max(-100.0, min(100.0, rel.affection + (rng.random() - 0.4) * 2.5))
                rel.trust = max(0.0, min(100.0, rel.trust + (rng.random() - 0.45) * 1.8))
                rel.salience = min(10.0, rel.salience + 0.15)
            else:
                # Slow salience fade for edges that didn't trigger an interaction.
                rel.salience = max(0.0, rel.salience - 0.03)

    def propagate_gossip(self, from_id: str, event_summary: str, valence: float, reach: int = 2) -> list[tuple[str, float]]:
        """Very simple gossip: salient events spread to mutual contacts with decay."""
        # Phase 1 stub — real version in SocialGraphAgent with proper graph traversal.
        affected: list[tuple[str, float]] = []
        for (a, b), rel in list(self.edges.items()):
            if a == from_id or b == from_id:
                # crude: touch a few neighbors
                affected.append((b if a == from_id else a, valence * 0.4))
        return affected[:reach]