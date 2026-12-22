"""NewsAgent unit tests.

Validates the world-news flavor slice:
  - The catalog loads with at least the audit-mandated 20 entries.
  - Positive ``world_econ_mood`` biases picks toward valence>=0 headlines.
  - Negative ``world_econ_mood`` biases picks toward valence<=0 headlines.
  - ``news_feed`` is trimmed to the last 30 entries each tick.
  - A replay at the same seed + year produces the same feed.
"""
from __future__ import annotations

from aetherweave.agents.base import RngFactory
from aetherweave.agents.news_agent import NewsAgent, load_news_catalog
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int) -> RngFactory:
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _solo_world(seed: int, *, mood: float = 0.0, current_year: int = 2000) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test Subject",
        birth_year=current_year - 20,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
        world_econ_mood=mood,
    )


def test_catalog_has_at_least_twenty_entries() -> None:
    """Audit notes mandate >= 20 entries so the rotation feels alive."""
    catalog = load_news_catalog()
    assert len(catalog) >= 20
    # Each entry parses through the _Headline pydantic gate, so just
    # spot-check that the templated form renders without KeyError.
    sample = catalog[0]
    rendered = sample.template.format(year=2030)
    assert "2030" in rendered


def test_positive_econ_mood_biases_toward_positive_headlines() -> None:
    """Run many ticks with strongly positive mood and verify the average
    valence of the resulting feed is meaningfully positive."""
    ws = _solo_world(seed=101, mood=0.9)
    agent = NewsAgent()
    for offset in range(30):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    valences = [item.valence for item in ws.news_feed]
    assert valences, "expected feed to be populated"
    mean_v = sum(valences) / len(valences)
    assert mean_v > 0.1


def test_negative_econ_mood_biases_toward_negative_headlines() -> None:
    """Mirror of the positive test — strong negative mood should pull
    the feed's mean valence below zero."""
    ws = _solo_world(seed=202, mood=-0.9)
    agent = NewsAgent()
    for offset in range(30):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
    valences = [item.valence for item in ws.news_feed]
    assert valences
    mean_v = sum(valences) / len(valences)
    assert mean_v < -0.1


def test_news_feed_trims_to_thirty() -> None:
    """Running far more than 30 ticks must leave the feed bounded.

    Picks-per-tick is bounded by 3, so after 100 ticks the raw count
    could reach 300; the trim must clamp it to 30 every time.
    """
    ws = _solo_world(seed=303, mood=0.0)
    agent = NewsAgent()
    for offset in range(100):
        year = ws.current_year + offset
        agent.tick(ws, year, _rng_factory(ws, year))
        assert len(ws.news_feed) <= 30
    assert len(ws.news_feed) == 30


def test_determinism_replay_produces_identical_feed() -> None:
    """Two NewsAgents on two identical worlds with the same seed must
    produce byte-identical feeds across many ticks."""
    ws_a = _solo_world(seed=909, mood=0.3)
    ws_b = _solo_world(seed=909, mood=0.3)
    agent_a = NewsAgent()
    agent_b = NewsAgent()
    for offset in range(15):
        year = ws_a.current_year + offset
        agent_a.tick(ws_a, year, _rng_factory(ws_a, year))
        agent_b.tick(ws_b, year, _rng_factory(ws_b, year))
    feed_a = [(item.year, item.headline, item.valence, tuple(item.tags)) for item in ws_a.news_feed]
    feed_b = [(item.year, item.headline, item.valence, tuple(item.tags)) for item in ws_b.news_feed]
    assert feed_a == feed_b


def test_tick_returns_no_events_and_does_not_touch_event_log() -> None:
    """NewsAgent is pure flavor — its contribution lives on news_feed,
    not the event log. Verify both invariants on a single tick."""
    ws = _solo_world(seed=42, mood=0.0)
    before_log = list(ws.event_log)
    agent = NewsAgent()
    out = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert out == []
    assert ws.event_log == before_log
    assert len(ws.news_feed) >= 1
