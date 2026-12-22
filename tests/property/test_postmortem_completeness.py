"""Property: the death screen is the union of every built subsystem.

get_postmortem must surface ALL subsystem state for any dead protagonist.
This is the completeness contract — as new subsystems land, each adds one
key here and this test gains one assertion, so the death screen can never
silently drop a system again (the bug this fixed: a postmortem that stopped
at ribbons and hid tombstone/secrets/aspirations/lineage/habituation/psyche).
"""
from __future__ import annotations

import pytest

from aetherweave.mcp_server import _postmortem_subsystems
from aetherweave.simulation import create_initial_world, default_director

_SEEDS: tuple[int, ...] = (0, 1, 7, 42, 100, 1729)

# Every subsystem key the death screen must carry.
_REQUIRED_KEYS = frozenset({
    "tombstone", "secrets", "aspirations", "habituation",
    "dominant_habituation_axis", "psyche", "dominant_psyche_voice",
    "dominant_psyche_register", "self_knowledge", "npc_cognition", "lineage",
    "coping_traits", "shed_coping_traits", "qualities", "clocks_active",
    "clocks_faced",
})


def _dead_world(seed: int):
    w = create_initial_world(seed=seed)
    d = default_director(w)
    for _ in range(120):
        if d.run_year().death_occurred:
            break
    return w


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_postmortem_surfaces_every_subsystem(seed: int) -> None:
    w = _dead_world(seed)
    if w.protagonist().death_year is None:
        pytest.skip(f"seed={seed}: survived 120 ticks")
    sub = _postmortem_subsystems(w, life_id=f"life_{seed}")
    missing = _REQUIRED_KEYS - set(sub)
    assert not missing, f"seed={seed}: postmortem missing subsystem keys {missing}"
    # The tombstone is itself a complete, verifiable artifact.
    assert sub["tombstone"]["fingerprint"]
    # Secrets / aspirations carry their shape.
    assert set(sub["secrets"]) == {"buried", "exposed", "hooks_against"}
    assert set(sub["aspirations"]) == {"achieved", "milestones_completed", "unfulfilled"}


@pytest.mark.property
@pytest.mark.parametrize("seed", _SEEDS)
def test_postmortem_subsystems_deterministic(seed: int) -> None:
    a = _dead_world(seed)
    b = _dead_world(seed)
    if a.protagonist().death_year is None:
        pytest.skip(f"seed={seed}: survived")
    assert _postmortem_subsystems(a, "L") == _postmortem_subsystems(b, "L")
