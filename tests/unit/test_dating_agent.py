"""DatingAgent unit tests.

Validates:
  - Tags a previously unmarked adult-NPC edge with ``dating`` when the
    formation roll succeeds; skips minors and edges already carrying
    a dating or marriage history kind.
  - Outside the [_AGE_MIN, _AGE_MAX] window the agent is a no-op.
  - Existing dating edges transition (dissolve or upgrade) within a
    long horizon; upgrade bumps affection + romance and tags romance.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.dating_agent import DatingAgent
from aetherweave.models import Character, Relationship, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _build_world(
    seed: int,
    *,
    current_year: int = 2000,
    prot_birth_year: int = 1975,  # age 25 at 2000
    openness: float = 1.5,
    extraversion: float = 1.5,
) -> WorldState:
    """High-trait protagonist by default so the 0.05-base probability is
    pulled into the saturation cap region; individual tests can override.
    """
    prot_id = "prot"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=prot_birth_year,
        is_protagonist=True,
        traits=TraitVector(openness=openness, extraversion=extraversion),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _attach_npc(
    ws: WorldState,
    *,
    npc_id: str,
    name: str,
    birth_year: int,
    affection: float = 30.0,
    history: list[dict] | None = None,
) -> Character:
    npc = Character(
        id=npc_id,
        name=name,
        birth_year=birth_year,
        traits=TraitVector(),
    )
    ws.characters[npc_id] = npc
    ws.graph.upsert(Relationship(
        from_id=ws.protagonist_id,
        to_id=npc_id,
        affection=affection,
        trust=40.0,
        salience=2.0,
        last_interact_year=ws.current_year - 1,
        history=history or [],
    ))
    return npc


def _has_kind(ws: WorldState, npc_id: str, kind: str) -> bool:
    rel = ws.graph.get(ws.protagonist_id, npc_id)
    if rel is None:
        return False
    return any(h.get("kind") == kind for h in rel.history)


def test_tags_eligible_adult_edge_with_dating_kind() -> None:
    """A high-trait protagonist with one eligible adult NPC edge
    eventually tags it ``dating`` within a few ticks. Minors and edges
    already carrying ``marriage`` are NEVER tagged.
    """
    ws = _build_world(seed=1)
    _attach_npc(ws, npc_id="adult_candidate", name="Avery", birth_year=1970)  # age 30
    _attach_npc(ws, npc_id="too_young", name="Theo", birth_year=1990)  # age 10
    _attach_npc(
        ws,
        npc_id="already_married",
        name="Mira",
        birth_year=1972,
        history=[{
            "year": 1998,
            "kind": "marriage",
            "delta_aff": 10.0,
            "delta_trust": 8.0,
            "summary": "married",
        }],
    )

    agent = DatingAgent()
    # Over a 30-tick horizon at the saturated 0.25 cap, the candidate
    # virtually always picks up the dating tag at least once.
    tagged = False
    for offset in range(30):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
        if _has_kind(ws, "adult_candidate", "dating"):
            tagged = True
            break

    assert tagged, "expected adult candidate to be tagged dating within 30 ticks"
    assert not _has_kind(ws, "too_young", "dating")
    # 'already_married' has a marriage kind — DatingAgent must never tag it.
    rel = ws.graph.get(ws.protagonist_id, "already_married")
    assert rel is not None
    assert not any(
        h.get("kind") == "dating" and h.get("year", 0) >= ws.current_year
        for h in rel.history
    )


def test_outside_age_window_is_noop() -> None:
    """A 12-year-old protagonist must NOT tag any dating edge even when
    a strong adult NPC edge is available — and a 60-year-old likewise.
    Horizons stay short so the protagonist's age never crosses into the
    active window mid-test.
    """
    # Age 12 at 2000; 3-tick horizon keeps the protagonist at 12..14 (< 16).
    ws_young = _build_world(seed=2, prot_birth_year=1988)
    _attach_npc(ws_young, npc_id="adult", name="Adult", birth_year=1965)

    # Age 60 at 2000; 10-tick horizon keeps the protagonist at 60..69 (> 50).
    ws_old = _build_world(seed=3, prot_birth_year=1940)
    _attach_npc(ws_old, npc_id="adult", name="Adult", birth_year=1955)

    agent = DatingAgent()
    for offset in range(3):
        year_y = ws_young.current_year + offset
        emitted_young = agent.tick(ws_young, year_y, _rng_factory(ws_young, year_y))
        assert emitted_young == []
        assert not _has_kind(ws_young, "adult", "dating")
    for offset in range(10):
        year_o = ws_old.current_year + offset
        emitted_old = agent.tick(ws_old, year_o, _rng_factory(ws_old, year_o))
        assert emitted_old == []
        assert not _has_kind(ws_old, "adult", "dating")


def test_existing_dating_edge_transitions_within_long_horizon() -> None:
    """An existing dating edge must eventually transition (dissolve OR
    upgrade) under the 20% per-tick rate; on upgrade, affection and
    romance both bump and a ``romance`` kind is recorded.
    """
    ws = _build_world(seed=5)
    _attach_npc(
        ws,
        npc_id="current",
        name="Rowan",
        birth_year=1972,
        affection=30.0,
        history=[{
            "year": ws.current_year - 1,
            "kind": "dating",
            "delta_aff": 0.0,
            "delta_trust": 0.0,
            "summary": "started dating",
        }],
    )
    rel_before = ws.graph.get(ws.protagonist_id, "current")
    assert rel_before is not None
    aff_before = rel_before.affection
    romance_before = rel_before.romance

    agent = DatingAgent()
    saw_transition_event = False
    upgrade_seen = False
    dissolve_seen = False
    for offset in range(40):
        year = ws.current_year + offset
        emitted = agent.tick(ws, year, _rng_factory(ws, year))
        for ev in emitted:
            if "dating_end" in ev.tags:
                saw_transition_event = True
                dissolve_seen = True
            if "romance" in ev.tags and "dating" in ev.tags:
                saw_transition_event = True
                upgrade_seen = True
        if saw_transition_event:
            break

    assert saw_transition_event, "expected at least one transition within 40 ticks at p=0.20"

    rel_after = ws.graph.get(ws.protagonist_id, "current")
    assert rel_after is not None
    if upgrade_seen:
        assert _has_kind(ws, "current", "romance")
        assert rel_after.affection > aff_before
        assert rel_after.romance > romance_before
    if dissolve_seen:
        assert _has_kind(ws, "current", "dating_end")


def test_formation_probability_clamped_to_cap() -> None:
    """Even an extreme trait stack can't drive the per-tick chance above
    the 0.25 cap. We exercise the helper directly.
    """
    from aetherweave.agents.dating_agent import _formation_probability

    # 0.05 * (1+2) * (1+2) = 0.45 → clamped to 0.25.
    assert _formation_probability(2.0, 2.0) == 0.25
    # Negative traits floor at 0 → base 0.05 unchanged.
    assert abs(_formation_probability(-1.0, -1.0) - 0.05) < 1e-9
    # Mid-range stays under cap and matches the formula.
    expected = 0.05 * (1.0 + 0.5) * (1.0 + 0.5)
    assert abs(_formation_probability(0.5, 0.5) - expected) < 1e-9
