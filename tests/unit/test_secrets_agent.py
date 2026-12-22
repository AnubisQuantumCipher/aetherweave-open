"""Unit tests for SecretsAgent — the leverage layer.

Covers derive (uncaught crime → secret), the severity floor, discovery →
hook, blackmail (friendly holder drains savings), exposure (resentful
holder flips the crime to caught + sentenced → incarceration cascade),
hook expiry, the incarceration gate, and determinism.
"""
from __future__ import annotations

import pytest

from aetherweave.agents.secrets_agent import SecretsAgent
from aetherweave.models import Character, CrimeRecord, Hook, Relationship, Secret, WorldState
from aetherweave.simulation.life_context import LifeContext, derive_life_context


def _rng_factory(ws: WorldState):
    from aetherweave.utils.rng import make_rng
    return lambda cat: make_rng(ws.seed, ws.current_year, cat)  # type: ignore[arg-type]


def _world(
    *,
    seed: int = 1,
    crimes: list[CrimeRecord] | None = None,
    savings: float = 200_000.0,
    notoriety: float = 0.0,
    current_year: int = 2025,
    birth_year: int = 1990,
) -> tuple[WorldState, Character]:
    prot = Character(id="p", name="Pat Vale", birth_year=birth_year, is_protagonist=True)
    prot.finances.liquid_savings = savings
    prot.notoriety = notoriety
    for cr in (crimes or []):
        prot.criminal_history.append(cr)
    ws = WorldState(seed=seed, current_year=current_year, protagonist_id="p", characters={"p": prot})
    return ws, prot


def _add_npc(ws: WorldState, npc_id: str, *, affection: float, salience: float = 4.0) -> None:
    ws.characters[npc_id] = Character(id=npc_id, name=f"{npc_id.title()} Cruz", birth_year=1990)
    # Holder→protagonist edge (drives blackmail-vs-expose disposition) and
    # protagonist→holder edge (gives the NPC salience in _salient_npcs).
    ws.graph.upsert(Relationship(from_id=npc_id, to_id="p", affection=affection, salience=salience))
    ws.graph.upsert(Relationship(from_id="p", to_id=npc_id, affection=affection, salience=salience))


# ---------------------------------------------------------------------- #
# Derive                                                                  #
# ---------------------------------------------------------------------- #


def test_uncaught_crime_becomes_secret() -> None:
    ws, prot = _world(crimes=[CrimeRecord(year=2020, kind="robbery", severity=0.9, caught=False)])
    SecretsAgent()._derive_secrets(ws, 2025)
    assert len(ws.secrets) == 1
    s = ws.secrets[0]
    assert s.kind == "uncaught_crime"
    assert s.subject_id == "p"
    assert s.source_event_kind == "robbery"
    assert s.severity == 0.9


def test_caught_crime_is_not_a_secret() -> None:
    ws, prot = _world(crimes=[CrimeRecord(year=2020, kind="robbery", severity=0.9, caught=True, sentence_years=6)])
    SecretsAgent()._derive_secrets(ws, 2025)
    assert ws.secrets == []


def test_petty_uncaught_crime_below_floor_is_not_a_secret() -> None:
    ws, prot = _world(crimes=[CrimeRecord(year=2020, kind="loitering", severity=0.1, caught=False)])
    SecretsAgent()._derive_secrets(ws, 2025)
    assert ws.secrets == []


def test_derive_is_idempotent() -> None:
    ws, prot = _world(crimes=[CrimeRecord(year=2020, kind="fraud", severity=0.7, caught=False)])
    agent = SecretsAgent()
    agent._derive_secrets(ws, 2025)
    agent._derive_secrets(ws, 2026)
    agent._derive_secrets(ws, 2027)
    assert len(ws.secrets) == 1  # no duplicates


# ---------------------------------------------------------------------- #
# Discovery                                                               #
# ---------------------------------------------------------------------- #


def test_discovery_creates_a_hook_over_time() -> None:
    ws, prot = _world(
        crimes=[CrimeRecord(year=2020, kind="robbery", severity=0.9, caught=False)],
        notoriety=0.6, seed=5,
    )
    _add_npc(ws, "rival", affection=30.0, salience=4.0)  # friendly-ish → blackmail later
    agent = SecretsAgent()
    discovered = False
    for yr in range(2025, 2060):
        ws.current_year = yr
        events = agent.tick(ws, yr, _rng_factory(ws))
        if any("discovery" in e.tags for e in events):
            discovered = True
            break
    assert discovered, "35 years and the secret was never discovered"
    assert any(h.target_id == "p" for h in ws.hooks)


def test_severe_secret_makes_strong_hook() -> None:
    ws, prot = _world(
        crimes=[CrimeRecord(year=2020, kind="murder", severity=0.95, caught=False)],
        notoriety=0.8, seed=9,
    )
    _add_npc(ws, "witness", affection=50.0, salience=4.0)
    agent = SecretsAgent()
    for yr in range(2025, 2060):
        ws.current_year = yr
        agent.tick(ws, yr, _rng_factory(ws))
        if ws.hooks:
            break
    assert ws.hooks and ws.hooks[0].strength == "strong"


# ---------------------------------------------------------------------- #
# Blackmail (friendly holder drains savings)                              #
# ---------------------------------------------------------------------- #


def test_blackmail_drains_savings() -> None:
    ws, prot = _world(savings=500_000.0, seed=3)
    secret = Secret(id="s1", kind="uncaught_crime", subject_id="p", severity=0.8,
                    origin_year=2020, source_event_kind="robbery")
    ws.secrets.append(secret)
    # Friendly holder (positive affection) → blackmail, not exposure.
    _add_npc(ws, "friend", affection=60.0, salience=4.0)
    ws.hooks.append(Hook(id="h1", holder_id="friend", target_id="p", secret_id="s1",
                         strength="strong", acquired_year=2024, expires_year=2099))
    agent = SecretsAgent()
    blackmailed = False
    for yr in range(2025, 2050):
        ws.current_year = yr
        events = agent.tick(ws, yr, _rng_factory(ws))
        if any("blackmail" in e.tags for e in events):
            blackmailed = True
            break
    assert blackmailed
    assert prot.finances.liquid_savings < 500_000.0
    # Secret stays buried; hook survives (recurring).
    assert not ws.secrets[0].exposed
    assert any(h.id == "h1" for h in ws.hooks)


# ---------------------------------------------------------------------- #
# Exposure (resentful holder → caught + sentenced → incarceration)        #
# ---------------------------------------------------------------------- #


def test_exposure_flips_crime_to_caught_and_incarcerates() -> None:
    ws, prot = _world(
        crimes=[CrimeRecord(year=2020, kind="robbery", severity=0.9, caught=False)],
        seed=5,
    )
    SecretsAgent()._derive_secrets(ws, 2025)
    secret = ws.secrets[0]
    # Resentful holder (negative affection) → exposure.
    _add_npc(ws, "enemy", affection=-70.0, salience=4.0)
    ws.hooks.append(Hook(id="h1", holder_id="enemy", target_id="p", secret_id=secret.id,
                         strength="strong", acquired_year=2024, expires_year=2099))
    agent = SecretsAgent()
    expose_year = None
    for yr in range(2025, 2055):
        ws.current_year = yr
        events = agent.tick(ws, yr, _rng_factory(ws))
        if any("exposure" in e.tags for e in events):
            expose_year = yr
            break
    assert expose_year is not None, "resentful holder never exposed the secret"
    # Secret latched.
    assert ws.secrets[0].exposed
    assert ws.secrets[0].exposed_year == expose_year
    # Crime flipped to caught, sentenced, conviction dated to exposure year.
    caught = [c for c in prot.criminal_history if c.caught]
    assert len(caught) == 1
    assert caught[0].sentence_years >= 1
    assert caught[0].year == expose_year
    # Hook burned.
    assert not any(h.target_id == "p" for h in ws.hooks)
    # Incarceration recognized next tick.
    ws.current_year = expose_year + 1
    ctx = derive_life_context(ws)
    assert ctx.status == "incarcerated"
    assert ctx.driving_cause == "robbery"


# ---------------------------------------------------------------------- #
# Expiry                                                                  #
# ---------------------------------------------------------------------- #


def test_unused_hook_expires() -> None:
    ws, prot = _world(seed=1)
    ws.secrets.append(Secret(id="s1", kind="uncaught_crime", subject_id="p", severity=0.3,
                             origin_year=2020, source_event_kind="theft"))
    ws.hooks.append(Hook(id="h1", holder_id="x", target_id="p", secret_id="s1",
                         strength="weak", acquired_year=2024, expires_year=2030))
    agent = SecretsAgent()
    ws.current_year = 2031
    agent._expire_hooks(ws, 2031)
    assert ws.hooks == []


# ---------------------------------------------------------------------- #
# Gates                                                                   #
# ---------------------------------------------------------------------- #


def test_incarcerated_pauses_discovery_and_usage() -> None:
    ws, prot = _world(
        crimes=[CrimeRecord(year=2020, kind="robbery", severity=0.9, caught=False)],
        seed=5,
    )
    _add_npc(ws, "rival", affection=-50.0, salience=4.0)
    object.__setattr__(ws, "_life_context", LifeContext(
        status="incarcerated", driving_cause="robbery", remaining_sentence_years=5,
        sentence_year_of_term=1, sentence_total_years=6,
        allowed_event_categories=frozenset({"health"}), suppressed_agents=frozenset(),
        income_must_be_zero=True, investment_growth_factor=0.0, active_conviction=None,
    ))
    agent = SecretsAgent()
    for yr in range(2025, 2050):
        ws.current_year = yr
        events = agent.tick(ws, yr, _rng_factory(ws))
        assert events == []  # no discovery/usage while incarcerated
    # But the secret was still derived.
    assert len(ws.secrets) == 1
    assert ws.hooks == []


# ---------------------------------------------------------------------- #
# Determinism                                                             #
# ---------------------------------------------------------------------- #


def test_secrets_arc_deterministic() -> None:
    def run() -> list[tuple[int, str]]:
        ws, prot = _world(
            crimes=[CrimeRecord(year=2020, kind="robbery", severity=0.9, caught=False)],
            notoriety=0.6, seed=42,
        )
        _add_npc(ws, "rival", affection=-40.0, salience=4.0)
        agent = SecretsAgent()
        timeline: list[tuple[int, str]] = []
        for yr in range(2025, 2060):
            ws.current_year = yr
            for e in agent.tick(ws, yr, _rng_factory(ws)):
                if "leverage" in e.tags:
                    timeline.append((yr, e.title))
        return timeline

    assert run() == run()
