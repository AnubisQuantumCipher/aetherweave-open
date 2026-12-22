"""Backstory wiring tests — every freshly-minted NPC carries a procedural
one-liner in ``Character.goals[0]``.

Covers all three spawn sites:

  * SocialAgent new-tie peer (``peer_<year>_<idx>``)
  * SocialAgent romantic-seed partner (``partner_<year>_<prot_id>``)
  * FamilyAgent child birth (``child_<year>_<idx>_<prot_id>``)

The grammar's diversity is already pinned by ``test_procedural_grammars``;
here we only assert (a) the wiring is live (goals[0] is non-empty for
every new NPC) and (b) the wiring doesn't collapse all NPCs onto the
same string (>=5 distinct first-goal entries across 5 fresh NPCs).
"""
from __future__ import annotations

from aetherweave.agents import FamilyAgent, SocialAgent
from aetherweave.models import Character, Relationship, TraitVector, WorldState
from aetherweave.simulation import create_initial_world
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _seed_romantic_edge(ws: WorldState, year: int, partner_id: str) -> None:
    """Identical shape to test_family_world's helper — pre-existing partner
    with the romantic_start marker so FamilyAgent's marriage gate fires."""
    partner = Character(
        id=partner_id,
        name="Seed Partner",
        birth_year=ws.protagonist().birth_year - 1,
        traits=TraitVector(agreeableness=0.6, traditionalism=0.6),
    )
    ws.characters[partner_id] = partner
    pid = ws.protagonist_id
    for src, dst in ((pid, partner_id), (partner_id, pid)):
        ws.graph.upsert(Relationship(
            from_id=src,
            to_id=dst,
            affection=80.0,
            trust=82.0,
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


def _drive_socials_until_n_npcs(target: int, *, max_seeds: int = 60) -> list[Character]:
    """Sweep SocialAgent across distinct seeds until ``target`` peer/partner
    NPCs accumulate. Returns them in spawn order. Bounded so a regression
    doesn't hang the suite.
    """
    agent = SocialAgent()
    out: list[Character] = []
    for seed in range(max_seeds):
        ws = create_initial_world(seed=seed)
        prot = ws.protagonist()
        # Push prot squarely into the romance window AND past the new-tie
        # toddler gate. age 27 clears both.
        ws.current_year = prot.birth_year + 27
        # Walk a handful of ticks so the random rolls have multiple shots.
        for offset in range(8):
            year = ws.current_year + offset
            agent.tick(ws, year, _rng_factory(ws, year))
            for cid, char in ws.characters.items():
                if char.is_protagonist:
                    continue
                if not (cid.startswith("peer_") or cid.startswith("partner_")):
                    continue
                if any(existing.id == cid for existing in out):
                    continue
                out.append(char)
                if len(out) >= target:
                    return out
    return out


def _drive_family_until_n_children(target: int, *, max_seeds: int = 30) -> list[Character]:
    """Sweep FamilyAgent across distinct seeds until ``target`` child NPCs
    accumulate from child-birth events.
    """
    agent = FamilyAgent()
    out: list[Character] = []
    for seed in range(max_seeds):
        ws = create_initial_world(seed=seed)
        prot = ws.protagonist()
        # Force the orientation ceiling so the child path fires reliably.
        prot.traits.agreeableness = 1.5
        prot.traits.traditionalism = 1.5
        ws.current_year = prot.birth_year + 26
        prot.values_alignment["marriage_year"] = float(ws.current_year - 3)
        _seed_romantic_edge(ws, ws.current_year - 3, partner_id=f"spouse_{seed}")
        for offset in range(16):
            year = ws.current_year + offset
            agent.tick(ws, year, _rng_factory(ws, year))
        for cid, char in ws.characters.items():
            if cid.startswith("child_") and not any(c.id == cid for c in out):
                out.append(char)
                if len(out) >= target:
                    return out
    return out


# ---------------------------------------------------------------------------
# SocialAgent: peers + partners
# ---------------------------------------------------------------------------


def test_new_social_npcs_carry_non_empty_backstory() -> None:
    npcs = _drive_socials_until_n_npcs(target=5)
    assert len(npcs) >= 5, f"only {len(npcs)} social NPCs spawned across sweep"
    for npc in npcs[:5]:
        assert npc.goals, f"{npc.id} spawned with empty goals"
        assert npc.goals[0].strip(), f"{npc.id} backstory is whitespace-only"
        # Length cap is 200 — leave headroom for the terminator we add.
        assert len(npc.goals[0]) <= 200, f"{npc.id} backstory exceeds 200 chars"


def test_new_social_npcs_have_distinct_backstories() -> None:
    npcs = _drive_socials_until_n_npcs(target=5)
    first_goals = [n.goals[0] for n in npcs[:5]]
    assert len(set(first_goals)) == 5, (
        f"social NPC backstories collapsed to {len(set(first_goals))} unique: {first_goals!r}"
    )


# ---------------------------------------------------------------------------
# FamilyAgent: children
# ---------------------------------------------------------------------------


def test_new_children_carry_non_empty_backstory() -> None:
    children = _drive_family_until_n_children(target=5)
    assert len(children) >= 5, f"only {len(children)} children born across sweep"
    for kid in children[:5]:
        assert kid.goals, f"{kid.id} born with empty goals"
        assert kid.goals[0].strip(), f"{kid.id} backstory is whitespace-only"
        assert len(kid.goals[0]) <= 200, f"{kid.id} backstory exceeds 200 chars"


def test_new_children_have_distinct_backstories() -> None:
    children = _drive_family_until_n_children(target=5)
    first_goals = [c.goals[0] for c in children[:5]]
    assert len(set(first_goals)) == 5, (
        f"child backstories collapsed to {len(set(first_goals))} unique: {first_goals!r}"
    )


# ---------------------------------------------------------------------------
# Determinism: rerunning the same seed reproduces the same backstories.
# ---------------------------------------------------------------------------


def test_social_backstory_is_deterministic_per_seed() -> None:
    """Two fresh worlds with the same seed must mint identical NPCs with
    identical backstories — same rng_factory category, same draw."""
    agent_a = SocialAgent()
    agent_b = SocialAgent()
    ws_a = create_initial_world(seed=4321)
    ws_b = create_initial_world(seed=4321)
    ws_a.current_year = ws_a.protagonist().birth_year + 27
    ws_b.current_year = ws_b.protagonist().birth_year + 27
    for offset in range(6):
        y_a = ws_a.current_year + offset
        y_b = ws_b.current_year + offset
        agent_a.tick(ws_a, y_a, _rng_factory(ws_a, y_a))
        agent_b.tick(ws_b, y_b, _rng_factory(ws_b, y_b))
    ids_a = {cid for cid in ws_a.characters if cid.startswith(("peer_", "partner_"))}
    ids_b = {cid for cid in ws_b.characters if cid.startswith(("peer_", "partner_"))}
    assert ids_a == ids_b, "social NPC spawn set diverged across identical seeds"
    for cid in sorted(ids_a):
        assert ws_a.characters[cid].goals == ws_b.characters[cid].goals, (
            f"backstory diverged for {cid}: {ws_a.characters[cid].goals!r} vs {ws_b.characters[cid].goals!r}"
        )
