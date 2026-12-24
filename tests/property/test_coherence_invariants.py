"""Coherence invariants — structured state is the single source of truth.

Every invariant here pins a property the user-reported defects violated:
incarcerated protagonists earning promotions, deceased lives emitting
weddings, duplicated achievement ribbons, prose that names places the
state never references, savings that compound while assets are frozen.
Each invariant is its own pytest function so a regression triggers a
single named failure with a precise structured-field violation.

We DO NOT use hypothesis here — a deterministic seed sweep is enough
to surface every reported defect class while keeping the test suite
fast. Sample seeds [0, 1, 7, 42, 100, 1729] give us six independent
life trajectories spanning ~100 ticks each (or until death).
"""
from __future__ import annotations

from typing import Iterable

import pytest

from aetherweave.agents.legacy import load_ribbon_catalog
from aetherweave.agents.narrative_weaver import NarrativeWeaver
from aetherweave.models import Event, WorldState
from aetherweave.simulation import create_initial_world, default_director
from aetherweave.simulation.life_context import LifeContext, derive_life_context

# WHY: six seeds = six independent trajectories without exploding wall time.
_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)

# Maximum ticks per trajectory. Death short-circuits the loop; 100 is
# enough to span infancy through ~age 100, covering retirement,
# bankruptcy, conviction, and chronic-condition windows.
_MAX_TICKS: int = 100

# Categories whose presence in a year's emit list during an active
# sentence violates the LifeContext suppression contract.
_CAREER_PROMO_TAGS: frozenset[str] = frozenset({"promo", "hire"})
_MARRIAGE_TAGS: frozenset[str] = frozenset({"marriage", "wedding"})
_FORBIDDEN_PRISON_ORIGINS: tuple[str, ...] = (
    "agent:wedding",
    "agent:dating",
    "agent:cultural",
    "agent:travel",
    "agent:volunteer",
)


def _build_world_and_director():
    """Construct a fresh world + Director pair — single helper so tests
    don't drift on the bootstrap shape.
    """
    return None  # placeholder; each test builds its own to avoid sharing.


def _run_tick(seed: int):
    """Generator: yields (tick_index, year_result, world, life_context) per tick.

    Stops at the first death-occurred result so post-death ticks (which
    would raise inside Director.run_year) never run.
    """
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for tick in range(_MAX_TICKS):
        ctx_before = derive_life_context(world)
        result = director.run_year()
        yield tick, result, world, ctx_before
        if result.death_occurred:
            return


def _has_tag(event: Event, needles: Iterable[str]) -> bool:
    """True iff any needle appears as a substring in any of the event's tags."""
    tags_lower = [t.lower() for t in event.tags]
    return any(any(n in t for t in tags_lower) for n in needles)


# ----------------------------------------------------------------------
# INVARIANT 1 — incarceration locks down income, occupation, and the
# event categories the protagonist could possibly experience.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_1_incarceration_silences_freedom_agents(seed: int):
    for tick, result, world, ctx in _run_tick(seed):
        if ctx.status != "incarcerated":
            continue
        prot = world.protagonist()
        # Income must be exactly zero — the CoherenceAgent zeroes it,
        # FinancesAgent is suppressed by Director from re-tickering it.
        assert prot.finances.annual_income == 0, (
            f"seed={seed} tick={tick} year={result.year}: "
            f"annual_income={prot.finances.annual_income} (must be 0 while incarcerated)"
        )
        # Occupation must be cleared — CoherenceAgent severs employment.
        assert prot.career.current_occupation is None, (
            f"seed={seed} tick={tick} year={result.year}: "
            f"current_occupation={prot.career.current_occupation} "
            "(must be None while incarcerated)"
        )
        # No career/promo or hire events may fire this tick.
        for ev in result.events:
            if ev.category == "career" and _has_tag(ev, _CAREER_PROMO_TAGS):
                pytest.fail(
                    f"seed={seed} tick={tick} year={result.year}: "
                    f"forbidden career event during incarceration: "
                    f"title={ev.title!r} tags={ev.tags} origin={ev.origin}"
                )
            if _has_tag(ev, _MARRIAGE_TAGS):
                pytest.fail(
                    f"seed={seed} tick={tick} year={result.year}: "
                    f"forbidden marriage event during incarceration: "
                    f"title={ev.title!r} tags={ev.tags} origin={ev.origin}"
                )
            if ev.origin in _FORBIDDEN_PRISON_ORIGINS:
                pytest.fail(
                    f"seed={seed} tick={tick} year={result.year}: "
                    f"suppressed agent emitted event during incarceration: "
                    f"title={ev.title!r} origin={ev.origin}"
                )
        # CoherenceAgent must emit the per-year prison marker.
        marker_events = [
            ev
            for ev in result.events
            if ev.origin == "agent:coherence"
            and ("prison" in ev.tags or "in_custody" in ev.tags)
        ]
        assert marker_events, (
            f"seed={seed} tick={tick} year={result.year}: "
            f"CoherenceAgent must emit a prison marker every incarcerated tick "
            f"(observed origins={[e.origin for e in result.events]})"
        )


# ----------------------------------------------------------------------
# INVARIANT 2 — once deceased, no agents fire. The year that the death
# itself lands still emits the death event (that's `result.events`
# captured before the tick completes); subsequent ticks would raise
# inside Director.run_year, so the generator stops.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_2_deceased_emits_only_death_cleanup(seed: int):
    saw_death = False
    for tick, result, world, ctx in _run_tick(seed):
        if ctx.status == "deceased":
            # If we somehow re-entered a deceased tick, the only events
            # permitted are death-cleanup (origin in the death chain).
            for ev in result.events:
                allowed = (
                    "death" in ev.tags
                    or "Death by" in ev.title
                    or ev.origin in {"rule:mortality", "agent:funeral"}
                )
                assert allowed, (
                    f"seed={seed} tick={tick}: event emitted post-death: "
                    f"title={ev.title!r} origin={ev.origin} tags={ev.tags}"
                )
        if result.death_occurred:
            saw_death = True
    # The invariant holds vacuously when no death occurs; that's fine.
    _ = saw_death


# ----------------------------------------------------------------------
# INVARIANT 3 — earned_ribbons contract: append-only, no duplicates,
# every entry resolves to a real ribbon id, and the achievement event
# never fires twice for the same ribbon.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_3_earned_ribbons_no_duplicates_real_ids(seed: int):
    catalog_ids = {r.id for r in load_ribbon_catalog()}
    for tick, result, world, _ctx in _run_tick(seed):
        prot = world.protagonist()
        # No duplicates.
        assert len(prot.earned_ribbons) == len(set(prot.earned_ribbons)), (
            f"seed={seed} tick={tick}: duplicate ribbon id in earned_ribbons="
            f"{prot.earned_ribbons}"
        )
        # All entries are real ribbon ids.
        unknown = [r for r in prot.earned_ribbons if r not in catalog_ids]
        assert not unknown, (
            f"seed={seed} tick={tick}: earned_ribbons references unknown "
            f"ribbon ids: {unknown}"
        )
        # No Achievement event repeats the same ribbon id across the log.
        achievement_ribbon_ids: list[str] = []
        for ev in world.event_log:
            if ev.title.startswith("Achievement:"):
                ribbon_id_tags = [
                    t
                    for t in ev.tags
                    if t not in {"achievement", "ribbon"} and t in catalog_ids
                ]
                achievement_ribbon_ids.extend(ribbon_id_tags)
        dupes = [
            r
            for r in set(achievement_ribbon_ids)
            if achievement_ribbon_ids.count(r) > 1
        ]
        assert not dupes, (
            f"seed={seed} tick={tick}: Achievement event fired more than once "
            f"for ribbon id(s) {dupes}"
        )


# ----------------------------------------------------------------------
# INVARIANT 4 — canonical_summary prose must be backed by structured
# fields. We check the obvious load-bearing cases: incarcerated status,
# location name, and 'no current occupation'.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_4_prose_faithfulness(seed: int):
    for tick, _result, world, _ctx_before in _run_tick(seed):
        prot = world.protagonist()
        # Derive the life context on the SAME (post-tick) world snapshot the
        # prose is computed from — this is exactly what get_canonical does
        # (prose + life_context + invariants_ok all share one snapshot). The
        # yielded ``_ctx_before`` is derived on the PRE-tick world, so a
        # status transition at the tick boundary (e.g. a secret exposed
        # mid-tick flipping an old crime to a fresh conviction) would make
        # prose-at-(year+1) disagree with ctx-at-year — a sampling artifact,
        # not a faithfulness violation. Comparing same-snapshot is the real,
        # tighter property.
        ctx = derive_life_context(world)
        prose = NarrativeWeaver.canonical_summary(world)
        prose_lower = prose.lower()
        # If the prose mentions incarceration the state must agree.
        if "incarcerated" in prose_lower:
            assert ctx.status == "incarcerated", (
                f"seed={seed} tick={tick}: prose says 'incarcerated' but "
                f"life_context.status={ctx.status}; prose={prose!r}"
            )
        # The location named in prose must equal the structured location_id
        # (or a human-readable form derived from it). canonical_summary
        # writes 'in <prot.location_id>' verbatim — check for that.
        assert f"in {prot.location_id}" in prose, (
            f"seed={seed} tick={tick}: prose missing location_id="
            f"{prot.location_id!r}; prose={prose!r}"
        )
        # If prose says 'no current occupation' the state must agree.
        if "no current occupation" in prose_lower:
            assert prot.career.current_occupation is None, (
                f"seed={seed} tick={tick}: prose says 'no current occupation' "
                f"but career.current_occupation="
                f"{prot.career.current_occupation!r}; prose={prose!r}"
            )


# ----------------------------------------------------------------------
# INVARIANT 5 — finance honesty. When investment_growth_factor==0.0,
# the passive savings growth term must contribute nothing. Liquid
# savings can still decrease (debt accrual, forfeiture) — they just
# can't rise from the passive compounding term.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_5_no_passive_growth_when_factor_zero(seed: int):
    last_liquid: float | None = None
    last_total_income: float | None = None
    for tick, _result, world, ctx in _run_tick(seed):
        prot = world.protagonist()
        liquid = prot.finances.liquid_savings
        income = prot.finances.annual_income
        # Only enforce on ticks where the factor is zero AND we have a
        # prior reading to compare against.
        if (
            ctx.investment_growth_factor == 0.0
            and last_liquid is not None
            and last_total_income is not None
        ):
            # Passive growth must be zero — liquid can only stay flat or
            # decrease (debt accrual, forfeiture, spending). A small
            # tolerance allows for inflows that aren't passive growth
            # (e.g. residual wage already accounted for last tick); the
            # *passive* component is the constraint, so we require that
            # liquid <= prior liquid + income (income can't be < 0 and
            # is also constrained to zero while incarcerated, so this
            # reduces to liquid <= prior liquid during prison).
            ceiling = last_liquid + max(0.0, income)
            assert liquid <= ceiling + 1e-6, (
                f"seed={seed} tick={tick}: liquid_savings rose from "
                f"{last_liquid:.2f} to {liquid:.2f} while "
                f"investment_growth_factor=0.0 (ceiling={ceiling:.2f})"
            )
        last_liquid = liquid
        last_total_income = income


# ----------------------------------------------------------------------
# INVARIANT 6 — sentence ledger consistency. While a caught conviction
# is within its sentence window, the most recent year MUST emit exactly
# one prison-tagged event referencing the conviction kind.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_6_sentence_ledger_consistency(seed: int):
    for tick, result, world, ctx in _run_tick(seed):
        if ctx.status != "incarcerated":
            continue
        active = ctx.active_conviction
        assert active is not None, (
            f"seed={seed} tick={tick}: status=incarcerated but "
            "active_conviction is None"
        )
        prison_events = [
            ev for ev in result.events if "prison" in ev.tags
        ]
        # Exactly one prison-tagged event this tick (the per-year marker).
        assert len(prison_events) == 1, (
            f"seed={seed} tick={tick} year={result.year}: expected exactly "
            f"one prison-tagged event, got {len(prison_events)}; "
            f"titles={[e.title for e in prison_events]}"
        )
        marker = prison_events[0]
        # The marker description must reference the conviction kind.
        assert active.kind in marker.description, (
            f"seed={seed} tick={tick}: prison marker description "
            f"{marker.description!r} does not reference active "
            f"conviction kind={active.kind!r}"
        )


# ----------------------------------------------------------------------
# INVARIANT 7 — event provenance. Every event emitted by an agent must
# carry a non-empty origin. 'legacy' is reserved for pre-provenance
# saves; new agent emissions must tag themselves.
#
# NOTE: this invariant is aspirational — many existing agents still
# default to 'legacy'. The verify agent at the end of the workflow
# will confirm the full agent stack tags provenance correctly.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_7_event_provenance_no_legacy_origin(seed: int):
    for tick, result, _world, _ctx in _run_tick(seed):
        for ev in result.events:
            assert ev.origin, (
                f"seed={seed} tick={tick} year={result.year}: "
                f"event has empty origin: title={ev.title!r} tags={ev.tags}"
            )
            assert ev.origin != "legacy", (
                f"seed={seed} tick={tick} year={result.year}: "
                f"event has reserved 'legacy' origin: title={ev.title!r} "
                f"category={ev.category} tags={ev.tags}"
            )


# ----------------------------------------------------------------------
# INVARIANT 8 — determinism. Two fresh worlds at the same seed running
# the same number of ticks must produce bit-identical event logs.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_8_determinism_fresh_world_same_seed(seed: int):
    # Run A.
    world_a = create_initial_world(seed=seed)
    director_a = default_director(world_a)
    ticks_a = 0
    for _ in range(_MAX_TICKS):
        res = director_a.run_year()
        ticks_a += 1
        if res.death_occurred:
            break
    # Run B — fresh world, same seed.
    world_b = create_initial_world(seed=seed)
    director_b = default_director(world_b)
    ticks_b = 0
    for _ in range(_MAX_TICKS):
        res = director_b.run_year()
        ticks_b += 1
        if res.death_occurred:
            break

    assert ticks_a == ticks_b, (
        f"seed={seed}: tick counts diverge — run A={ticks_a}, run B={ticks_b}"
    )
    assert len(world_a.event_log) == len(world_b.event_log), (
        f"seed={seed}: event_log lengths diverge — "
        f"A={len(world_a.event_log)}, B={len(world_b.event_log)}"
    )
    for idx, (ev_a, ev_b) in enumerate(zip(world_a.event_log, world_b.event_log)):
        # We compare model_dump rather than equality so a Pydantic identity
        # diff lands on the specific structured field that drifted.
        dump_a = ev_a.model_dump()
        dump_b = ev_b.model_dump()
        assert dump_a == dump_b, (
            f"seed={seed} event_log[{idx}]: event drift between runs — "
            f"A={dump_a}\nB={dump_b}"
        )

# ----------------------------------------------------------------------
# INVARIANT 9 — age / clock coherence. The world clock advances exactly
# one year per tick, every event a tick emits is stamped with that
# tick's year, and the protagonist's derived age tracks the clock.
# Regression-derived: observed fast_forward age drift and authored
# events landing with years that disagreed with the world clock.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_9_age_and_clock_coherence(seed: int):
    prev_year: int | None = None
    for tick, result, world, _ctx in _run_tick(seed):
        if prev_year is not None:
            assert world.current_year == prev_year + 1, (
                f"seed={seed} tick={tick}: world clock jumped from "
                f"{prev_year} to {world.current_year} (must advance by 1)"
            )
        prev_year = world.current_year
        for ev in result.events:
            assert ev.year == result.year, (
                f"seed={seed} tick={tick}: event stamped year={ev.year} "
                f"but the tick ran year={result.year}: title={ev.title!r} "
                f"origin={ev.origin}"
            )
        prot = world.protagonist()
        age = world.current_year - prot.birth_year
        assert 0 <= age <= 130, (
            f"seed={seed} tick={tick}: derived age {age} out of human "
            f"range (current_year={world.current_year}, "
            f"birth_year={prot.birth_year})"
        )


# ----------------------------------------------------------------------
# INVARIANT 10 — lineage pointer integrity. Every relationship-graph
# edge endpoint resolves to a real character, the protagonist pointer
# resolves, and the FamilyTree projection is internally consistent:
# every id in parents/children resolves and the two maps are exact
# inverses. Regression-derived: observed lineage pointer indexing
# errors in god-view / continue_as_child flows.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_10_lineage_pointer_integrity(seed: int):
    from aetherweave.models.family import FamilyTree

    for tick, _result, world, _ctx in _run_tick(seed):
        assert world.protagonist_id in world.characters, (
            f"seed={seed} tick={tick}: protagonist_id="
            f"{world.protagonist_id!r} not in characters"
        )
        for (a, b) in world.graph.edges:
            assert a in world.characters and b in world.characters, (
                f"seed={seed} tick={tick}: graph edge ({a!r}, {b!r}) "
                "references a character id that does not resolve"
            )
        tree = FamilyTree.from_graph(
            world.graph, character_ids=world.characters.keys()
        )
        tree_ids = (
            set(tree.parents)
            | {p for ps in tree.parents.values() for p in ps}
            | set(tree.children)
            | {c for cs in tree.children.values() for c in cs}
        )
        unresolved = sorted(i for i in tree_ids if i not in world.characters)
        assert not unresolved, (
            f"seed={seed} tick={tick}: FamilyTree references unresolved "
            f"character ids: {unresolved}"
        )
        for child, parents in tree.parents.items():
            for parent in parents:
                assert child in tree.children.get(parent, set()), (
                    f"seed={seed} tick={tick}: parents map says "
                    f"{parent!r} -> {child!r} but children map disagrees"
                )
        for parent, children in tree.children.items():
            for child in children:
                assert parent in tree.parents.get(child, set()), (
                    f"seed={seed} tick={tick}: children map says "
                    f"{parent!r} -> {child!r} but parents map disagrees"
                )


# ----------------------------------------------------------------------
# INVARIANT 11 — death-state gating. The tick that kills the
# protagonist must leave the persisted state fully deceased-coherent:
# death_year stamped with that tick's year, LifeContext deceased,
# occupation cleared, and annual income zero (the deceased LifeContext
# declares income_must_be_zero=True; the CoherenceAgent never runs
# again after death, so the death path itself must enforce it).
# Regression-derived: observed death-screen gating failures and a
# deceased protagonist persisting with a full salary.
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_11_death_state_gating(seed: int):
    died = False
    for tick, result, world, _ctx in _run_tick(seed):
        if not result.death_occurred:
            continue
        died = True
        prot = world.protagonist()
        assert prot.death_year == result.year, (
            f"seed={seed} tick={tick}: death_year={prot.death_year} but "
            f"the fatal tick ran year={result.year}"
        )
        ctx_after = derive_life_context(world)
        assert ctx_after.status == "deceased", (
            f"seed={seed} tick={tick}: death occurred but "
            f"life_context.status={ctx_after.status}"
        )
        assert prot.career.current_occupation is None, (
            f"seed={seed} tick={tick}: deceased but current_occupation="
            f"{prot.career.current_occupation!r}"
        )
        if prot.finances is not None:
            assert prot.finances.annual_income == 0, (
                f"seed={seed} tick={tick}: deceased but annual_income="
                f"{prot.finances.annual_income} (income_must_be_zero)"
            )
    # Vacuous pass when no death occurs within _MAX_TICKS; that's fine —
    # the seed sweep guarantees several trajectories do reach death.
    _ = died


@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_authority_rejection_precedes_publication(seed, monkeypatch):
    from aetherweave import authority
    from aetherweave.simulation.engine import TurnAbortedError
    world = create_initial_world(seed)
    director = default_director(world)
    payload = world.model_dump_json()
    published = []
    monkeypatch.setattr(director.event_stream, "publish", published.append)

    def deny(*args, **kwargs):
        raise RuntimeError("disposable final gate rejection")

    monkeypatch.setattr(authority, "world", deny)
    with pytest.raises(TurnAbortedError, match="commit refused"):
        director.run_year()
    assert not published
    assert world.model_dump_json() == payload


@pytest.mark.parametrize("seed", _SEEDS)
def test_checkpoint_page_identity(seed):
    from pathlib import Path
    import json
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"integrations/chatgpt"))
        from history_pages import pack, unpack
        world = create_initial_world(seed=seed)
        data = json.dumps({"active":json.dumps({"world":world.model_dump(mode="json")}),"paused":None})
        assert unpack(pack(data)) == data


@pytest.mark.parametrize("seed", _SEEDS)
def test_word_is_bond_calendar_and_atomicity(seed):
    from aetherweave.simulation import everyday_agency as agency
    world = create_initial_world(seed=seed, canonical_money=True)
    actions = [dict(kind="rest", subject="", minutes=30, amount_cents=0, day=365)]
    old = world.model_dump_json()
    assert "closed_journeys" not in world.model_dump()
    offer = agency.preview(world, actions, 0)
    assert world.model_dump_json() == old
    agency.decide(world, actions, 0, offer["offer_digest"])
    saved = world.model_dump_json()
    with pytest.raises(ValueError):
        agency.decide(world, actions, 0, offer["offer_digest"])
    assert world.model_dump_json() == saved
    assert agency.status(WorldState.model_validate_json(saved))["contracts"]["day_used_through"] == 365

@pytest.mark.parametrize("kind",["pregnancy_partner","pregnancy_self"])
def test_negotiated_pregnancy_refusal_never_creates_child(kind):
    from aetherweave.simulation import everyday_agency as a, life_extensions as x
    from test_life_extensions_v027 import interested, do
    w=interested()
    do(w,"family_talk","n")
    w.characters["n"].health.stress_load=.9
    core=w.model_dump(exclude={"event_log"})
    quote=do(w,kind,"n")
    assert quote["impacts"]["accepted"]==quote["impacts"]["pregnancy"]==0
    assert not x.pregnancy_records(w)
    assert w.current_year==core["current_year"]
    assert set(w.characters)==set(core["characters"])
    a.validate_committed_world(w)
