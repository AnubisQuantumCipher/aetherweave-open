"""GriefAgent unit tests.

Asserts the contract:
  - Death of a bonded NPC last tick fires a grief event with the right
    shape (category=family, title=Lost {name}, ripple_horizon=5,
    stress + mental_stability impacts present).
  - A distant NPC (no edge, or below both bond thresholds) does NOT
    trigger grief even if they die on the same tick.
  - When more than three bonded NPCs die in the same year, only three
    events fire — and impacts are still applied for those three.
  - Impacts the agent emits flow through ``apply_event_impacts`` exactly
    like any curator/agent event, raising stress_load and lowering
    mental_stability on the protagonist.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.grief_agent import GriefAgent
from aetherweave.models import (
    Character,
    Event,
    Relationship,
    TraitVector,
    WorldState,
)
from aetherweave.simulation.events import apply_event_impacts
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _world(seed: int, *, current_year: int = 2000) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Protagonist",
        birth_year=current_year - 30,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _add_npc(
    ws: WorldState,
    npc_id: str,
    *,
    name: str,
    death_year: int | None,
    bond: float | None,
    affection: float = 0.0,
) -> None:
    """Add an NPC and optionally wire a protagonist->NPC edge.

    ``bond`` is the edge salience to set; pass ``None`` to skip the edge
    entirely (the "distant stranger" case).
    """
    ws.characters[npc_id] = Character(
        id=npc_id,
        name=name,
        birth_year=ws.current_year - 40,
        is_protagonist=False,
        death_year=death_year,
        traits=TraitVector(),
    )
    if bond is None:
        return
    ws.graph.upsert(Relationship(
        from_id=ws.protagonist_id,
        to_id=npc_id,
        affection=affection,
        salience=bond,
    ))


def test_bonded_npc_death_triggers_grief() -> None:
    """An NPC with salience > 2.0 dying last tick fires a grief event."""
    ws = _world(seed=1, current_year=2000)
    # Death last year — tick year 2000 reacts to deaths from 1999.
    _add_npc(ws, "mom", name="Mother", death_year=1999, bond=5.0, affection=80.0)

    events = GriefAgent().tick(ws, year=ws.current_year, rng_factory=_rng_factory(ws, ws.current_year))

    assert len(events) == 1
    ev = events[0]
    assert ev.category == "family"
    assert ev.title == "Lost Mother"
    assert "loss" in ev.tags
    assert "grief" in ev.tags
    assert ev.ripple_horizon == 5
    assert ev.impacts["stress_load"] == 0.20
    assert ev.impacts["mental_stability"] == -8.0
    assert ev.involved == ["mom"]


def test_distant_npc_death_does_not_trigger() -> None:
    """An NPC with no edge — or with an edge below both thresholds —
    does NOT trigger grief, even if they died on the right tick.
    """
    ws = _world(seed=2, current_year=2000)
    # No edge at all.
    _add_npc(ws, "stranger", name="Stranger", death_year=1999, bond=None)
    # Edge below both bond thresholds (salience 1.0 <= 2.0, affection
    # 10.0 <= 50.0).
    _add_npc(ws, "acquaintance", name="Acquaintance", death_year=1999, bond=1.0, affection=10.0)

    events = GriefAgent().tick(ws, year=ws.current_year, rng_factory=_rng_factory(ws, ws.current_year))

    assert events == []


def test_grief_cap_three_per_tick() -> None:
    """Five bonded NPCs dying in the same prior year produces exactly
    three grief events, ranked by salience (strongest first)."""
    ws = _world(seed=3, current_year=2000)
    for i, sal in enumerate([9.0, 8.0, 7.0, 6.0, 5.0]):
        _add_npc(ws, f"npc_{i}", name=f"NPC {i}", death_year=1999, bond=sal, affection=70.0)

    events = GriefAgent().tick(ws, year=ws.current_year, rng_factory=_rng_factory(ws, ws.current_year))

    assert len(events) == 3
    # Strongest-bond first → npc_0, npc_1, npc_2.
    assert [ev.title for ev in events] == ["Lost NPC 0", "Lost NPC 1", "Lost NPC 2"]


def test_impacts_apply_through_event_impacts() -> None:
    """The impacts the agent emits flow through ``apply_event_impacts``
    the same way every other agent's events do — stress rises, mental
    stability falls.
    """
    ws = _world(seed=4, current_year=2000)
    _add_npc(ws, "dad", name="Father", death_year=1999, bond=4.0, affection=70.0)

    prot = ws.protagonist()
    baseline_stress = prot.health.stress_load
    baseline_mental = prot.health.mental_stability

    events = GriefAgent().tick(ws, year=ws.current_year, rng_factory=_rng_factory(ws, ws.current_year))
    assert len(events) == 1
    apply_event_impacts(ws, events[0])

    assert ws.protagonist().health.stress_load > baseline_stress
    assert ws.protagonist().health.mental_stability < baseline_mental
    # Exact deltas (clamped against bounds — baseline + delta stays in-range).
    assert abs((ws.protagonist().health.stress_load - baseline_stress) - 0.20) < 1e-9
    assert abs((ws.protagonist().health.mental_stability - baseline_mental) - (-8.0)) < 1e-9


def test_death_two_years_ago_does_not_trigger() -> None:
    """Only ``death_year == year - 1`` qualifies. A death two ticks back
    is already absorbed and must not re-fire."""
    ws = _world(seed=5, current_year=2000)
    _add_npc(ws, "old_loss", name="Old Loss", death_year=1998, bond=5.0, affection=80.0)

    events = GriefAgent().tick(ws, year=ws.current_year, rng_factory=_rng_factory(ws, ws.current_year))
    assert events == []


def test_high_affection_alone_qualifies() -> None:
    """Affection > 50 with low salience is still a bond — grief fires."""
    ws = _world(seed=6, current_year=2000)
    # Salience 1.0 is below threshold, but affection 70 clears the gate.
    _add_npc(ws, "friend", name="Friend", death_year=1999, bond=1.0, affection=70.0)

    events = GriefAgent().tick(ws, year=ws.current_year, rng_factory=_rng_factory(ws, ws.current_year))
    assert len(events) == 1
    assert events[0].title == "Lost Friend"


def test_determinism_replay_same_seed() -> None:
    """Two independent ticks against identical worlds produce identical
    event lists — the agent is reading rng_factory but the rule path is
    fully deterministic on the world.
    """
    def build() -> WorldState:
        ws = _world(seed=7, current_year=2000)
        _add_npc(ws, "a", name="Alpha", death_year=1999, bond=5.0, affection=80.0)
        _add_npc(ws, "b", name="Beta", death_year=1999, bond=4.0, affection=70.0)
        return ws

    ws1, ws2 = build(), build()
    e1 = GriefAgent().tick(ws1, year=2000, rng_factory=_rng_factory(ws1, 2000))
    e2 = GriefAgent().tick(ws2, year=2000, rng_factory=_rng_factory(ws2, 2000))
    assert [ev.title for ev in e1] == [ev.title for ev in e2]
    assert [ev.involved for ev in e1] == [ev.involved for ev in e2]
