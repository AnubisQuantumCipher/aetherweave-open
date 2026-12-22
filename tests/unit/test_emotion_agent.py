"""Unit tests for EmotionAgent — event impacts + per-year decay."""
from __future__ import annotations

import random

import pytest

from aetherweave.agents.emotion_agent import EmotionAgent
from aetherweave.models import Character, Event, TraitVector, WorldState


def _world_with_protagonist(*, seed: int = 1) -> WorldState:
    prot = Character(
        id="prot",
        name="P",
        birth_year=2000,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=2030,
        protagonist_id=prot.id,
        characters={prot.id: prot},
    )


def _rng_factory(world: WorldState):
    def factory(category: str) -> random.Random:
        from aetherweave.utils.rng import make_rng
        return make_rng(world.seed, world.current_year, category)  # type: ignore[arg-type]
    return factory


def test_emotion_agent_no_events_just_decays() -> None:
    """When the year has no fresh events, the agent applies a clean
    decay pass and nothing else."""
    world = _world_with_protagonist()
    world.protagonist().emotions.apply_delta({"joy": 0.6})
    pre_joy = world.protagonist().emotions.joy

    agent = EmotionAgent()
    emitted = agent.tick(world, world.current_year, _rng_factory(world))

    assert emitted == []  # never emits events
    # Joy dropped by the decay factor.
    assert world.protagonist().emotions.joy < pre_joy


def test_emotion_agent_applies_marriage_impact() -> None:
    """A wedding-tagged event in the current year pushes joy + anticipation
    up and lifts sadness down (post-decay)."""
    world = _world_with_protagonist(seed=7)
    world.event_log.append(Event(
        year=world.current_year,
        category="social",
        title="Wedding day",
        description="The ceremony itself.",
        tags=["wedding", "marriage", "ceremony"],
        origin="agent:wedding",
    ))
    agent = EmotionAgent()
    agent.tick(world, world.current_year, _rng_factory(world))

    e = world.protagonist().emotions
    assert e.joy > 0.4   # marriage(+0.40) + wedding(+0.30) → 0.70 pre-decay
    assert e.anticipation > 0.2


def test_emotion_agent_applies_funeral_impact() -> None:
    """A funeral-tagged event drives sadness up and joy down."""
    world = _world_with_protagonist(seed=11)
    world.event_log.append(Event(
        year=world.current_year,
        category="family",
        title="Funeral attended",
        description="The ritual itself: a service, a graveside, a wake.",
        tags=["funeral", "loss"],
        origin="agent:funeral",
    ))
    agent = EmotionAgent()
    agent.tick(world, world.current_year, _rng_factory(world))

    e = world.protagonist().emotions
    assert e.sadness > 0.3
    # joy starts at 0 and the delta is negative → clamps to 0 (not negative)
    assert e.joy == 0.0


def test_emotion_agent_ignores_other_year_events() -> None:
    """Events from non-current years contribute nothing — the agent
    scans only ``year == world.current_year``."""
    world = _world_with_protagonist(seed=13)
    world.event_log.append(Event(
        year=world.current_year - 5,  # past event — must not contribute
        category="social",
        title="Wedding day",
        description="from 5 years ago",
        tags=["wedding", "marriage"],
        origin="agent:wedding",
    ))
    agent = EmotionAgent()
    agent.tick(world, world.current_year, _rng_factory(world))

    # Nothing should have been applied; mood stays neutral.
    e = world.protagonist().emotions
    assert e.total_intensity() == 0.0


def test_emotion_agent_category_fallback_when_no_tag_matches() -> None:
    """An event with no known tags still gets a small per-category bump
    via the fallback table — keeps the vector responsive."""
    world = _world_with_protagonist(seed=17)
    world.event_log.append(Event(
        year=world.current_year,
        category="chaos",
        title="A weird year",
        description="something happened",
        tags=["mystery_tag"],  # not in _TAG_IMPACTS
        origin="rule:curator",
    ))
    agent = EmotionAgent()
    agent.tick(world, world.current_year, _rng_factory(world))

    e = world.protagonist().emotions
    # chaos fallback: surprise +0.15, fear +0.10 (post-decay)
    assert e.surprise > 0.0
    assert e.fear > 0.0


def test_emotion_agent_multiple_events_accumulate() -> None:
    """Several events in the same year stack their impacts additively."""
    world = _world_with_protagonist(seed=19)
    world.event_log.extend([
        Event(
            year=world.current_year,
            category="career",
            title="Promoted",
            description="x",
            tags=["promo", "achievement"],
            origin="agent:career",
        ),
        Event(
            year=world.current_year,
            category="social",
            title="New friend",
            description="x",
            tags=["new_tie"],
            origin="agent:social",
        ),
    ])
    agent = EmotionAgent()
    agent.tick(world, world.current_year, _rng_factory(world))

    e = world.protagonist().emotions
    # promo+achievement contribute joy 0.30 + 0.35 = 0.65 pre-decay;
    # new_tie adds joy 0.08; clamps to 1.0 after first delta cap, then
    # additional deltas, then *0.88 decay.
    assert e.joy > 0.5


def test_emotion_agent_deterministic_under_same_world() -> None:
    """Running the agent on two identical worlds with identical event
    logs produces bit-identical emotion vectors."""
    w1 = _world_with_protagonist(seed=23)
    w2 = _world_with_protagonist(seed=23)
    for w in (w1, w2):
        w.event_log.append(Event(
            year=w.current_year,
            category="chaos",
            title="Heist",
            description="x",
            tags=["robbery", "crime"],
            origin="authored",
        ))
    agent = EmotionAgent()
    agent.tick(w1, w1.current_year, _rng_factory(w1))
    agent.tick(w2, w2.current_year, _rng_factory(w2))

    assert w1.protagonist().emotions.model_dump() == w2.protagonist().emotions.model_dump()
