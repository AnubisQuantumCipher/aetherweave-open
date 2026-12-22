"""AchievementNotifierAgent unit tests.

Validates:
  - A ribbon that becomes attainable fires exactly one social Event with
    the expected title/tags/impacts shape and ripple_horizon=1.
  - The same ribbon does not re-fire on a subsequent tick even when the
    criteria still pass.
  - Ribbons whose criteria do not pass remain silent.
  - The peak_vitality sentinel attached during evaluation is cleaned up
    so the protagonist model stays Pydantic-clean across ticks.

Scenarios are hand-built so the predicate is exercised directly — the goal
is to validate the notifier's gating + one-shot latch, not the engine's
randomness.
"""
from __future__ import annotations

from aetherweave.agents.achievement_notifier_agent import AchievementNotifierAgent
from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _bare_world(
    *,
    seed: int = 1,
    birth_year: int = 1900,
    current_year: int = 1985,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Subject",
        birth_year=birth_year,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def test_attainable_ribbon_fires_single_social_event() -> None:
    """A protagonist past age 85 satisfies ``marathon_run`` (final_age_min:85)
    — the agent must emit exactly one Achievement event with the expected
    shape on the tick that observation lands."""
    ws = _bare_world(seed=11, birth_year=1900, current_year=1986)  # age 86
    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    matching = [e for e in events if e.tags and "marathon_run" in e.tags]
    assert len(matching) == 1, f"expected one marathon_run event, got: {events}"
    ev = matching[0]
    assert ev.category == "social"
    assert ev.title.startswith("Achievement: ")
    assert ev.ripple_horizon == 1
    assert set(["achievement", "ribbon", "marathon_run"]).issubset(set(ev.tags))
    assert ev.impacts.get("mental_stability") == 3.0
    assert ev.year == ws.current_year


def test_ribbon_does_not_refire_on_subsequent_tick() -> None:
    """The one-shot latch must prevent the same ribbon from firing twice
    even when criteria still pass on the next tick."""
    ws = _bare_world(seed=12, birth_year=1900, current_year=1986)  # age 86
    agent = AchievementNotifierAgent()
    first = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert any("marathon_run" in e.tags for e in first)

    # Advance world a year — criteria for marathon_run still pass (age 87).
    ws.current_year = 1987
    second = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert not any("marathon_run" in e.tags for e in second), (
        f"marathon_run re-fired on second tick: {second}"
    )


def test_unattainable_ribbons_stay_silent() -> None:
    """A short-lived protagonist with no career history must not earn the
    age-gated ribbons (marathon_run, nine_lives, steady_anchor, etc.)."""
    ws = _bare_world(seed=13, birth_year=2000, current_year=2020)  # age 20
    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    forbidden = {"marathon_run", "nine_lives", "steady_anchor", "iron_constitution"}
    fired_ids = {tag for ev in events for tag in ev.tags if tag in forbidden}
    assert not fired_ids, f"unreachable ribbons fired: {fired_ids}"


def test_peak_vitality_sentinel_cleaned_up_after_tick() -> None:
    """The peak_vitality side-channel attribute must be removed after the
    tick so the Pydantic model round-trips cleanly."""
    ws = _bare_world(seed=14, birth_year=1900, current_year=1986)
    agent = AchievementNotifierAgent()
    agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    prot = ws.protagonist()
    assert not hasattr(prot, "_legacy_peak_vitality")
    Character.model_validate(prot.model_dump())


def test_death_gated_ribbon_does_not_fire_while_alive() -> None:
    """``cut_short`` (final_age_max: 40) trivially "passes" while the
    protagonist is alive because _final_age reports the current age. Awarding
    it mid-life was the user-reported "Achievement: Cut Short at age 6" bug.
    The notifier must skip any "_max"-gated ribbon until death lands.
    """
    ws = _bare_world(seed=15, birth_year=1990, current_year=1996)  # age 6
    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    fired = [e for e in events if "cut_short" in e.tags]
    assert fired == [], f"cut_short should not fire mid-life: got {fired!r}"


def test_death_gated_ribbon_fires_after_death() -> None:
    """Once death_year is set the "_max"-gated ribbon can finally settle —
    cut_short at final_age == 25 should award on the death tick.
    """
    ws = _bare_world(seed=16, birth_year=1990, current_year=2015)
    prot = ws.protagonist()
    prot.death_year = 2015  # died at 25 — clearly inside cut_short's final_age_max:40
    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    fired = [e for e in events if "cut_short" in e.tags]
    assert len(fired) == 1, f"cut_short should fire after death: got {fired!r}"


def test_min_gated_ribbon_still_fires_while_alive() -> None:
    """Death gating must not regress the in-life path: ``marathon_run``
    (final_age_min:85) should still fire when a living protagonist crosses
    the threshold — _final_age returns current age when alive.
    """
    ws = _bare_world(seed=17, birth_year=1900, current_year=1987)  # age 87
    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    fired = [e for e in events if "marathon_run" in e.tags]
    assert len(fired) == 1, f"marathon_run should fire at 87: got {fired!r}"
