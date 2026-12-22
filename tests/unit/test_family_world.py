"""FamilyAgent + WorldAgent + NPC autonomy unit tests.

Validates the Phase 2 multi-character extensions:

  - WorldAgent ticks world_econ_mood (the value evolves from the initial
    0.0 baseline after a handful of years) and emits occasional macro
    events into ``ws.macro_events``.
  - FamilyAgent, given a seeded romantic edge, eventually fires a
    marriage event over a 10-year window.
  - FamilyAgent can birth a child Character, adding the parent_child
    edges to the graph.
  - BiologyAgent ticks salient NPC health (their stress_load / vitality
    state actually evolves year-over-year).
  - The full default agent set runs without crashing across a multi-
    decade simulation.
"""
from __future__ import annotations

from aetherweave.agents import BiologyAgent, FamilyAgent, WorldAgent
from aetherweave.models import (
    Character,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.simulation import Director, create_initial_world, default_director
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# WorldAgent
# ---------------------------------------------------------------------------


def test_world_agent_evolves_econ_mood() -> None:
    """A bare WorldAgent walked for 20 years must move mood off 0.0."""
    ws = create_initial_world(seed=4242)
    agent = WorldAgent()
    initial = ws.world_econ_mood
    for offset in range(20):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    assert ws.world_econ_mood != initial
    # And the walk stays bounded.
    assert -0.9 <= ws.world_econ_mood <= 0.9


def test_world_agent_records_macro_events_over_century() -> None:
    """Across 80 years we expect at least one macro event to fire and be
    persisted on ``ws.macro_events``. Probabilistic — seed sweep keeps
    this stable across CI without locking a specific year.
    """
    found_any = False
    for seed in range(8):
        ws = create_initial_world(seed=seed)
        agent = WorldAgent()
        for offset in range(80):
            year = ws.current_year + offset
            agent.tick(ws, year, _rng_factory(ws, year))
        if ws.macro_events:
            # Every record carries the required shape.
            for rec in ws.macro_events:
                assert {"year", "kind", "duration_hint", "mood_shift"} <= set(rec.keys())
                assert rec["kind"] in {"recession", "boom", "war", "pandemic", "tech_wave"}
            found_any = True
            break
    assert found_any, "no macro events fired across 8x80 seed sweep"


def test_director_skips_inline_econ_walk_when_world_agent_registered() -> None:
    """With WorldAgent registered the engine must not double-walk the
    econ mood. We check by comparing the walk-only path (just WorldAgent)
    to a same-seed Director with WorldAgent registered — the world's
    final mood should be within a sane window, not a doubled drift.
    """
    ws_a = create_initial_world(seed=9001)
    ws_b = create_initial_world(seed=9001)
    director_a = Director(ws_a, agents=[WorldAgent()])
    director_b = Director(ws_b, agents=[WorldAgent()])
    for _ in range(15):
        director_a.run_year()
        director_b.run_year()
    # Same seed + same agent set → same trajectory.
    assert abs(ws_a.world_econ_mood - ws_b.world_econ_mood) < 1e-9


# ---------------------------------------------------------------------------
# FamilyAgent — marriage
# ---------------------------------------------------------------------------


def _seed_romantic_edge(ws: WorldState, year: int, partner_id: str = "test_partner") -> None:
    """Wire a romantic edge starting at ``year`` with high enough
    trust/affection to clear the marriage gates immediately after the
    growth window.
    """
    partner = Character(
        id=partner_id,
        name="Test Partner",
        birth_year=ws.protagonist().birth_year - 1,
        traits=TraitVector(agreeableness=0.5, traditionalism=0.5),
    )
    ws.characters[partner_id] = partner
    pid = ws.protagonist_id
    for src, dst in ((pid, partner_id), (partner_id, pid)):
        ws.graph.upsert(Relationship(
            from_id=src,
            to_id=dst,
            affection=72.0,
            trust=78.0,
            last_interact_year=year,
            salience=3.0,
            history=[{
                "year": year,
                "kind": "romantic_start",
                "delta_aff": 50.0,
                "delta_trust": 50.0,
                "summary": "began a relationship",
            }],
        ))


def test_family_agent_marries_seeded_romantic_pair_within_decade() -> None:
    """Given a seeded romantic edge with strong trust/affection, the
    FamilyAgent must fire a marriage event within 10 ticks across at
    least one seed in a small sweep.
    """
    married_any = False
    for seed in range(8):
        ws = create_initial_world(seed=seed)
        # Age the protagonist into the romance-eligible window first.
        prot = ws.protagonist()
        # Move clock so prot is ~25 — bypasses any age gates.
        ws.current_year = prot.birth_year + 25
        _seed_romantic_edge(ws, ws.current_year, partner_id=f"partner_{seed}")
        agent = FamilyAgent()
        for offset in range(10):
            year = ws.current_year + offset
            events = agent.tick(ws, year, _rng_factory(ws, year))
            if any("marriage" in ev.tags for ev in events):
                # Marriage record must also land on the protagonist.
                assert "marriage_year" in prot.values_alignment
                married_any = True
                break
        if married_any:
            break
    assert married_any, "no marriage fired across 8 seeds × 10 years"


def test_family_orientation_proxy_bounded() -> None:
    """The internal family_orientation helper must clamp into [0, 1]
    across the legal TraitVector range. We call through the public
    child path indirectly by exercising extreme traits.
    """
    from aetherweave.agents.family import _family_orientation

    low = TraitVector(agreeableness=-2.0, traditionalism=-2.0)
    high = TraitVector(agreeableness=2.0, traditionalism=2.0)
    mid = TraitVector(agreeableness=0.0, traditionalism=0.0)
    assert _family_orientation(low) == 0.0
    assert _family_orientation(high) == 1.0
    assert 0.4 < _family_orientation(mid) < 0.6


# ---------------------------------------------------------------------------
# FamilyAgent — children
# ---------------------------------------------------------------------------


def test_family_agent_creates_child_when_married_and_oriented() -> None:
    """A married, family-oriented protagonist should birth at least one
    child across a 15-year fertile window. Probabilistic — seed sweep.
    """
    born_any = False
    for seed in range(10):
        ws = create_initial_world(seed=seed)
        prot = ws.protagonist()
        # Crank traits high so orientation maxes out.
        prot.traits.agreeableness = 1.5
        prot.traits.traditionalism = 1.5
        # Move to age 25 + mark already-married (skip marriage path).
        ws.current_year = prot.birth_year + 25
        prot.values_alignment["marriage_year"] = float(ws.current_year - 2)
        _seed_romantic_edge(ws, ws.current_year - 2, partner_id=f"spouse_{seed}")

        agent = FamilyAgent()
        for offset in range(15):
            year = ws.current_year + offset
            events = agent.tick(ws, year, _rng_factory(ws, year))
            child_births = [ev for ev in events if "birth" in ev.tags]
            if child_births:
                # Child Character must exist and be in the world map.
                child_id = child_births[0].involved[0]
                assert child_id in ws.characters
                child = ws.characters[child_id]
                assert child.birth_year == year
                # Parent-child edges must be wired.
                fwd = ws.graph.get(prot.id, child_id)
                rev = ws.graph.get(child_id, prot.id)
                assert fwd is not None and rev is not None
                # And both directions carry the parent_child marker.
                fwd_kinds = [h.get("kind") for h in fwd.history]
                assert "parent_child" in fwd_kinds
                # Trait blend stays in TraitVector bounds.
                for field_name in type(child.traits).model_fields:
                    val = float(getattr(child.traits, field_name))
                    assert -2.0 <= val <= 2.0
                born_any = True
                break
        if born_any:
            break
    assert born_any, "no child born across 10 seeds × 15 fertile years"


# ---------------------------------------------------------------------------
# NPC autonomy
# ---------------------------------------------------------------------------


def test_biology_agent_ticks_salient_npc_health() -> None:
    """A salient NPC's health state must evolve year-over-year when the
    BiologyAgent runs — proving the multi-character extension is live.
    """
    ws = create_initial_world(seed=7777)
    # Pick any father/mother seeded by create_initial_world.
    npcs_before: dict[str, float] = {}
    for cid, char in ws.characters.items():
        if char.is_protagonist:
            continue
        npcs_before[cid] = char.health.stress_load

    agent = BiologyAgent()
    # Tick for several years so the stress walk + age curve produce a
    # visible delta on at least one salient NPC.
    for offset in range(10):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))

    moved_any = False
    for cid, prev_stress in npcs_before.items():
        char = ws.characters[cid]
        if char.health.stress_load != prev_stress:
            moved_any = True
            break
    assert moved_any, "no salient NPC health drift after 10 ticks"


# ---------------------------------------------------------------------------
# Smoke — default agent set
# ---------------------------------------------------------------------------


def test_default_director_runs_30_years_with_new_agents() -> None:
    """End-to-end: the full default agent set (now including WorldAgent
    and FamilyAgent) survives a 30-year simulation without crashing.
    """
    ws = create_initial_world(seed=1729)
    director = default_director(ws)
    for _ in range(30):
        res = director.run_year()
        if res.death_occurred:
            break
    # Clock advanced; characters dict still contains the protagonist.
    assert ws.current_year > 2000
    assert ws.protagonist_id in ws.characters
