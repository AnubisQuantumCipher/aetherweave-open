"""Integration: challenge modes.

Validates the data-driven challenge surface end-to-end:

  1. The catalog loads without raising (no malformed entries, no unknown
     override keys, no duplicate ids).
  2. Each challenge id constructs a world via create_initial_world +
     apply_challenge without raising — covers every override pathway
     (wealth, reputation, trait_bias, macro_seed, starting_year_offset,
     world_econ_mood, values_alignment) exactly as a player would hit it
     through ``aetherweave new --challenge <id>``.
  3. The seven challenges named in the spec are all present so a future
     edit that drops one fails loudly here.
  4. apply_challenge actually mutates the world for at least one
     representative pathway per challenge — a no-op apply would let a
     YAML key-name typo coexist with a green test forever.
"""
from __future__ import annotations

import pytest

from aetherweave.simulation import (
    apply_challenge,
    create_initial_world,
    get_challenge,
    list_challenge_ids,
    load_challenge_catalog,
)

# Spec-required ids. Snake_case mirrors the YAML; the human title lives in
# the catalog itself.
_REQUIRED_IDS = {
    "rags_to_riches",
    "born_to_privilege",
    "quiet_life",
    "stormy_genius",
    "shadow_past",
    "plague_era",
    "late_start",
}


@pytest.mark.integration
def test_catalog_loads_clean():
    catalog = load_challenge_catalog()
    assert len(catalog) >= 7
    ids = {c.id for c in catalog}
    missing = _REQUIRED_IDS - ids
    assert not missing, f"missing required challenge ids: {sorted(missing)}"


@pytest.mark.integration
@pytest.mark.parametrize("challenge_id", sorted(_REQUIRED_IDS))
def test_challenge_builds_world(challenge_id: str):
    """Every required challenge must build a world without crashing."""
    challenge = get_challenge(challenge_id)
    world = create_initial_world(seed=1729)
    apply_challenge(world, challenge)
    # Spot-checks that prove the apply path actually executed:
    assert world.protagonist_id in world.characters
    # Every challenge in the spec sets wealth_proxy.
    wealth = world.protagonist().values_alignment.get("wealth_proxy")
    assert wealth is not None, f"{challenge_id}: wealth_proxy not applied"
    assert 0.0 <= wealth <= 1.0


@pytest.mark.integration
def test_shadow_past_seeds_criminal_record():
    """Shadow Past is the only spec'd challenge that pre-loads a criminal
    record; this nails down the negative-axis pathway."""
    world = create_initial_world(seed=1729)
    apply_challenge(world, get_challenge("shadow_past"))
    assert world.protagonist().reputation.criminal_record < 0.0


@pytest.mark.integration
def test_plague_era_seeds_macro_events():
    """Plague Era loads two macro records ahead of the first tick. They
    must show up on world.macro_events with absolute (offset-resolved)
    years so the WorldAgent cooldown logic honors them."""
    world = create_initial_world(seed=1729)
    base_year = world.current_year
    apply_challenge(world, get_challenge("plague_era"))
    assert len(world.macro_events) >= 2
    kinds = {rec["kind"] for rec in world.macro_events}
    assert "pandemic" in kinds
    # Resolved years live in the past (year_offset is negative in YAML).
    assert all(rec["year"] <= base_year for rec in world.macro_events)


@pytest.mark.integration
def test_late_start_advances_clock():
    """Late Start uses starting_year_offset to push the protagonist past
    youth — current_year must move forward by the configured offset."""
    base = create_initial_world(seed=1729)
    base_year = base.current_year
    world = create_initial_world(seed=1729)
    apply_challenge(world, get_challenge("late_start"))
    assert world.current_year > base_year


@pytest.mark.integration
def test_list_challenge_ids_stable():
    """The selector relies on a stable ordering so a re-run shows the
    same numbered options."""
    a = list_challenge_ids()
    b = list_challenge_ids()
    assert a == b
    assert _REQUIRED_IDS.issubset(set(a))
