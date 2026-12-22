"""Achievement engine integration tests.

These cover the rewritten idempotency contract and the structural-state
gating discipline:

  - Idempotency: a ribbon is awarded exactly once even if its predicate
    keeps passing on later ticks. The latch lives on
    ``Character.earned_ribbons`` (persisted) instead of a transient agent
    set, so save/load preserves it.
  - Structural gating: ribbons that previously rode flavor proxies
    (distinct occupations as a "travel" stand-in) now read structured
    state directly. A protagonist who never left their hometown does
    NOT earn ``the_globetrotter`` regardless of how many job titles they
    held.
  - long_marriage truth-source: gated on ``values_alignment["marriage_year"]``
    (the family system's actual write), not on the presence of a
    "wedding" event in the log.
  - through_the_storms truth-source: gated on
    ``len(prot.health.chronic_conditions) >= N``, not on a tag.
  - LifeContext: deceased protagonist emits no Events from the notifier
    (consistent with the Director's fan-out gate).
"""
from __future__ import annotations

from pathlib import Path

from aetherweave.agents.achievement_notifier_agent import AchievementNotifierAgent
from aetherweave.models import Character, Event, TraitVector, WorldState
from aetherweave.persistence.store import load_world, save_world
from aetherweave.utils.rng import make_rng


def _rng_factory(ws: WorldState, year: int):
    return lambda cat: make_rng(ws.seed, year, cat)  # type: ignore[arg-type]


def _bare_world(
    *,
    seed: int,
    birth_year: int = 1900,
    current_year: int = 1985,
    death_year: int | None = None,
) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Subject",
        birth_year=birth_year,
        death_year=death_year,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=current_year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


# --------------------------------------------------------------------- #
# Idempotency.                                                          #
# --------------------------------------------------------------------- #


def test_same_world_evaluated_twice_fires_each_ribbon_once() -> None:
    """Two ticks on the same world (criteria unchanged) must emit the
    marathon_run achievement exactly once across both ticks combined."""
    ws = _bare_world(seed=101, birth_year=1900, current_year=1986)  # age 86
    agent = AchievementNotifierAgent()
    first = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    ws.current_year = 1987  # criteria still pass
    second = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))

    marathon_events = [e for e in (*first, *second) if "marathon_run" in e.tags]
    assert len(marathon_events) == 1
    # The latch landed on the persisted field, not on a transient set.
    assert "marathon_run" in ws.protagonist().earned_ribbons


def _redirect_data_dir(monkeypatch, tmp_path: Path) -> None:
    """Pin both persistence callsites to a per-test tmp dir so save_world
    /load_world don't pollute the operator's real ZirOS data dir."""
    from aetherweave.persistence import store as _store

    monkeypatch.setattr(_store, "get_data_dir", lambda: tmp_path)


def test_persisted_earned_ribbons_survive_save_load(tmp_path, monkeypatch) -> None:
    """Save a world after a ribbon fires, reload it, run the notifier
    again — the ribbon must NOT re-emit because earned_ribbons round-tripped."""
    _redirect_data_dir(monkeypatch, tmp_path)
    (tmp_path / "lives").mkdir(exist_ok=True)
    ws = _bare_world(seed=102, birth_year=1900, current_year=1986)
    agent = AchievementNotifierAgent()
    first = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert any("marathon_run" in e.tags for e in first)
    assert "marathon_run" in ws.protagonist().earned_ribbons

    # Round-trip through disk; a fresh agent on the reloaded world must
    # honor the persisted latch.
    save_world(ws, life_id="achv_test")
    reloaded = load_world("achv_test")
    assert "marathon_run" in reloaded.protagonist().earned_ribbons

    fresh_agent = AchievementNotifierAgent()
    second = fresh_agent.tick(
        reloaded, reloaded.current_year, _rng_factory(reloaded, reloaded.current_year)
    )
    assert not any("marathon_run" in e.tags for e in second)


def test_reloaded_save_with_earned_ribbons_does_not_reemit(tmp_path, monkeypatch) -> None:
    """An operator who hand-seeds earned_ribbons on a Character (e.g. a
    migration that promotes existing lives) must not see those ribbons
    re-emitted on the next tick. The latch is the persisted set itself."""
    _redirect_data_dir(monkeypatch, tmp_path)
    (tmp_path / "lives").mkdir(exist_ok=True)
    ws = _bare_world(seed=103, birth_year=1900, current_year=1986)
    ws.protagonist().earned_ribbons = ["marathon_run", "nine_lives"]
    save_world(ws, life_id="achv_test2")
    reloaded = load_world("achv_test2")
    agent = AchievementNotifierAgent()
    events = agent.tick(
        reloaded, reloaded.current_year, _rng_factory(reloaded, reloaded.current_year)
    )
    fired_ids = {tag for ev in events for tag in ev.tags if tag in {"marathon_run", "nine_lives"}}
    assert fired_ids == set()


# --------------------------------------------------------------------- #
# Structural gating: globetrotter is location-driven, not title-driven. #
# --------------------------------------------------------------------- #


def test_globetrotter_requires_distinct_locations() -> None:
    """A long-lived protagonist with three job titles but only one
    lifetime location (Silverhill) must NOT earn the_globetrotter.
    This is the user-reported "Globetrotter for someone who never left
    Silverhill" disease."""
    from aetherweave.models.career import CareerEvent

    ws = _bare_world(seed=201, birth_year=1900, current_year=1985)  # age 85
    prot = ws.protagonist()
    # Three distinct job titles — the OLD criterion would have fired.
    for idx, (year, title) in enumerate(
        [(1925, "Clerk"), (1940, "Manager"), (1960, "Director")]
    ):
        prot.career.history.append(
            CareerEvent(year=year, kind="hire" if idx == 0 else "pivot", title=title)
        )
    # Manufacture three "chaos" risk events so the risk_events_min:3
    # gate also passes; the ribbon would now fire iff the location gate
    # also clears, which we are about to verify it does NOT.
    for y in (1930, 1945, 1955):
        ws.event_log.append(
            Event(year=y, category="chaos", title="x", description="x")
        )
    # Only one location ever lived at.
    prot.location_id_history = ["hometown"]

    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert not any("the_globetrotter" in e.tags for e in events)
    assert "the_globetrotter" not in prot.earned_ribbons


def test_globetrotter_fires_when_three_distinct_locations() -> None:
    """Same protagonist shape as the negative case, but with three
    distinct entries in location_id_history — the_globetrotter must
    fire exactly once."""
    from aetherweave.models.career import CareerEvent

    ws = _bare_world(seed=202, birth_year=1900, current_year=1985)
    prot = ws.protagonist()
    prot.career.history.append(CareerEvent(year=1925, kind="hire", title="Clerk"))
    for y in (1930, 1945, 1955):
        ws.event_log.append(
            Event(year=y, category="chaos", title="x", description="x")
        )
    prot.location_id_history = ["hometown", "capitol", "tokyo"]

    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    fired = [e for e in events if "the_globetrotter" in e.tags]
    assert len(fired) == 1
    assert "the_globetrotter" in prot.earned_ribbons


# --------------------------------------------------------------------- #
# long_marriage is structured-state gated.                              #
# --------------------------------------------------------------------- #


def test_long_marriage_requires_actual_marriage_year() -> None:
    """A protagonist whose event_log contains a 'wedding'-style event but
    whose values_alignment never received a marriage_year must NOT earn
    long_marriage — the predicate reads the structured field, not flavor."""
    ws = _bare_world(seed=301, birth_year=1900, current_year=1985)  # age 85
    prot = ws.protagonist()
    # Pure flavor: a "wedding" event in the log, no marriage_year recorded.
    ws.event_log.append(
        Event(
            year=1925,
            category="family",
            title="Wedding",
            description="The bells rang.",
            tags=["wedding", "marriage"],
        )
    )
    assert "marriage_year" not in prot.values_alignment

    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert not any("long_marriage" in e.tags for e in events)
    assert "long_marriage" not in prot.earned_ribbons


def test_long_marriage_fires_with_marriage_year_and_40_years() -> None:
    """Marriage at 1930, current year 1985 = 55 years — long_marriage
    (marriage_years_min: 40) must fire."""
    ws = _bare_world(seed=302, birth_year=1900, current_year=1985)
    prot = ws.protagonist()
    prot.values_alignment["marriage_year"] = float(1930)
    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    fired = [e for e in events if "long_marriage" in e.tags]
    assert len(fired) == 1
    assert "long_marriage" in prot.earned_ribbons


# --------------------------------------------------------------------- #
# through_the_storms is structured-state gated.                         #
# --------------------------------------------------------------------- #


def test_through_the_storms_requires_chronic_conditions() -> None:
    """A long-lived protagonist with zero chronic conditions must NOT
    earn the chronic_burden ribbon (title 'Through the Storms')."""
    ws = _bare_world(seed=401, birth_year=1900, current_year=1985)  # age 85
    prot = ws.protagonist()
    assert prot.health.chronic_conditions == []

    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert not any("chronic_burden" in e.tags for e in events)


def test_through_the_storms_fires_with_two_chronic_conditions() -> None:
    """Two chronic conditions + final_age_min:65 — chronic_burden fires."""
    from aetherweave.models.health import Condition

    ws = _bare_world(seed=402, birth_year=1900, current_year=1985)
    prot = ws.protagonist()
    prot.health.chronic_conditions = [
        Condition(name="arthritis", severity=0.4, onset_year=1955),
        Condition(name="hypertension", severity=0.5, onset_year=1965),
    ]

    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    fired = [e for e in events if "chronic_burden" in e.tags]
    assert len(fired) == 1
    assert "chronic_burden" in prot.earned_ribbons


# --------------------------------------------------------------------- #
# LifeContext gate: deceased protagonists emit nothing.                 #
# --------------------------------------------------------------------- #


def test_deceased_protagonist_emits_zero_events() -> None:
    """The notifier honors the LifeContext 'deceased' verdict — even if
    every criterion in the catalog passes, no Events are emitted because
    the achievement loop is a *living-life* recognition path."""
    from aetherweave.simulation.life_context import derive_life_context

    ws = _bare_world(seed=501, birth_year=1900, current_year=1990, death_year=1990)
    # derive_life_context reads prot.death_year and returns status='deceased'
    object.__setattr__(ws, "_life_context", derive_life_context(ws))

    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    assert events == []


# --------------------------------------------------------------------- #
# Origin provenance.                                                    #
# --------------------------------------------------------------------- #


def test_emitted_event_carries_agent_origin_tag() -> None:
    """Every notifier-emitted event must carry origin='agent:achievement_notifier'
    so the event-log audit trail can attribute it correctly."""
    ws = _bare_world(seed=601, birth_year=1900, current_year=1986)
    agent = AchievementNotifierAgent()
    events = agent.tick(ws, ws.current_year, _rng_factory(ws, ws.current_year))
    achv = [e for e in events if e.title.startswith("Achievement: ")]
    assert achv, "expected at least one achievement event"
    assert all(e.origin == "agent:achievement_notifier" for e in achv)
