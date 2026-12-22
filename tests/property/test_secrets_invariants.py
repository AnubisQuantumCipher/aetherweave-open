"""Property invariants for the Secrets / Hooks leverage subsystem.

Five invariants across six seeds and full life runs:

  i.   REFERENTIAL INTEGRITY: every Hook references a Secret that exists,
       and every Secret's subject is a character that exists.

  ii.  EXPOSURE IS A ONE-WAY LATCH: a secret that becomes exposed never
       reverts to buried across the rest of the life.

  iii. EXPOSED CRIME LEDGER CONSISTENCY: whenever a protagonist secret is
       exposed, the matching criminal_history entry is caught with a
       sentence, and the sentence ledger derived from it stays consistent
       (sentence_year_of_term in [1, sentence_total_years]).

  iv.  HOOKS DECAY, NEVER IMMORTAL: no live hook persists past its
       expires_year.

  v.   DETERMINISM: same seed → identical (secret, hook) history at every
       tick across two independent runs.
"""
from __future__ import annotations

import pytest

from aetherweave.simulation import create_initial_world, default_director
from aetherweave.simulation.life_context import derive_life_context

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)


# ----------------------------------------------------------------------
# INVARIANT i — referential integrity
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_hooks_and_secrets_reference_real_entities(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for _ in range(90):
        result = director.run_year()
        secret_ids = {s.id for s in world.secrets}
        for h in world.hooks:
            assert h.secret_id in secret_ids, (
                f"seed={seed} year={result.year}: hook {h.id} references "
                f"missing secret {h.secret_id}"
            )
            assert h.holder_id in world.characters, (
                f"seed={seed} year={result.year}: hook holder {h.holder_id} "
                f"is not a character"
            )
        for s in world.secrets:
            assert s.subject_id in world.characters, (
                f"seed={seed} year={result.year}: secret {s.id} subject "
                f"{s.subject_id} is not a character"
            )
        if result.death_occurred:
            return


# ----------------------------------------------------------------------
# INVARIANT ii — exposure is a one-way latch
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_exposure_never_reverts(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    once_exposed: set[str] = set()
    for _ in range(90):
        result = director.run_year()
        for s in world.secrets:
            if s.exposed:
                once_exposed.add(s.id)
            else:
                assert s.id not in once_exposed, (
                    f"seed={seed} year={result.year}: secret {s.id} reverted "
                    f"from exposed to buried"
                )
        if result.death_occurred:
            return


# ----------------------------------------------------------------------
# INVARIANT iii — exposed crime ledger consistency
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_exposed_secret_has_caught_crime(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for _ in range(90):
        result = director.run_year()
        prot = world.protagonist()
        exposed = [
            s for s in world.secrets
            if s.subject_id == prot.id and s.exposed and s.kind == "uncaught_crime"
        ]
        for s in exposed:
            # The matching crime (by kind) must now be caught somewhere in
            # history with a positive sentence.
            matching_caught = [
                c for c in prot.criminal_history
                if c.kind == s.source_event_kind and c.caught and c.sentence_years > 0
            ]
            assert matching_caught, (
                f"seed={seed} year={result.year}: exposed secret {s.id} has "
                f"no caught+sentenced crime of kind {s.source_event_kind}"
            )
        # Sentence ledger stays consistent whenever incarcerated.
        ctx = derive_life_context(world)
        if ctx.status == "incarcerated":
            assert 1 <= ctx.sentence_year_of_term <= ctx.sentence_total_years, (
                f"seed={seed} year={result.year}: sentence ledger inconsistent "
                f"({ctx.sentence_year_of_term}/{ctx.sentence_total_years})"
            )
        if result.death_occurred:
            return


# ----------------------------------------------------------------------
# INVARIANT iv — hooks never outlive their expiry
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_hooks_respect_expiry(seed: int) -> None:
    world = create_initial_world(seed=seed)
    director = default_director(world)
    for _ in range(90):
        result = director.run_year()
        for h in world.hooks:
            if h.expires_year is not None:
                assert world.current_year < h.expires_year, (
                    f"seed={seed} year={world.current_year}: hook {h.id} "
                    f"lived past expiry {h.expires_year}"
                )
        if result.death_occurred:
            return


# ----------------------------------------------------------------------
# INVARIANT v — same-seed determinism
# ----------------------------------------------------------------------


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_invariant_secrets_arc_deterministic(seed: int) -> None:
    def run() -> list[tuple]:
        world = create_initial_world(seed=seed)
        director = default_director(world)
        arc: list[tuple] = []
        for _ in range(60):
            result = director.run_year()
            arc.append((
                tuple((s.id, s.exposed) for s in world.secrets),
                tuple((h.id, h.used) for h in world.hooks),
            ))
            if result.death_occurred:
                break
        return arc

    assert run() == run(), f"seed={seed}: secrets arc diverged across two runs"
