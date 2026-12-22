"""Unit tests for Fog of Self — Pillar A (self_image divergence engine).

These pin the SSOT-load-bearing contract: the FogOfSelfAgent floats a
*self-flattering* belief away from the truth ledgers, but it (a) stays
bounded, (b) is deterministic, and (c) NEVER mutates a truth ledger
(isolation). The gap it opens is the fog.
"""
from __future__ import annotations

from aetherweave.agents.fog_of_self import (
    SELF_AXES,
    FogOfSelfAgent,
    axis_divergences,
    compute_defensiveness,
    compute_self_fog,
    compute_truth,
)
from aetherweave.models import Character, WorldState
from aetherweave.utils.rng import make_rng


def _factory(ws):
    return lambda c: make_rng(ws.seed, ws.current_year, c)


def _world(seed=1, year=2025):
    prot = Character(id="p", name="P", birth_year=1985, is_protagonist=True)
    return WorldState(seed=seed, current_year=year, protagonist_id="p", characters={"p": prot})


def _make_deluded(prot) -> None:
    """Craft a low-truth, high-defensiveness protagonist: cruel, breaking,
    guilty, actively coping — the maximal candidate for self-delusion."""
    prot.habituation = {"cruelty": 8, "kindness": 1}
    prot.health.stress_load = 0.9
    prot.health.mental_stability = 20.0
    prot.karma = -80.0
    prot.coping_traits = ["workaholism", "isolation", "drinking"]


# ---- boundedness + empty-state -------------------------------------------

def test_fresh_protagonist_has_zero_fog() -> None:
    w = _world()
    # Agent never ran → blank self_image → trivially un-deluded.
    assert w.protagonist().self_image == {}
    assert compute_self_fog(w.protagonist()) == 0.0


def test_first_tick_initializes_belief_to_truth() -> None:
    # On first exposure a fresh self knows itself accurately: belief is
    # seeded to truth exactly, so fog is still 0 immediately after one tick.
    w = _world()
    prot = w.protagonist()
    _make_deluded(prot)
    FogOfSelfAgent().tick(w, 2025, _factory(w))
    assert set(prot.self_image) == set(SELF_AXES)
    assert compute_self_fog(prot) == 0.0


def test_self_image_stays_bounded_over_many_years() -> None:
    w = _world()
    prot = w.protagonist()
    _make_deluded(prot)
    agent = FogOfSelfAgent()
    for yr in range(2025, 2070):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
        assert all(0.0 <= v <= 1.0 for v in prot.self_image.values())
        assert 0.0 <= compute_self_fog(prot) <= 1.0


# ---- the favorable bias (the core mechanic) ------------------------------

def test_delusion_grows_upward_away_from_truth() -> None:
    w = _world()
    prot = w.protagonist()
    _make_deluded(prot)
    agent = FogOfSelfAgent()
    for yr in range(2025, 2045):  # ~20 years to converge
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    truth = compute_truth(prot)
    # Belief sits ABOVE truth on every axis — self-flattering denial.
    for axis in SELF_AXES:
        assert prot.self_image[axis] > truth[axis] + 0.2, axis
    # And the aggregate fog is severe for a maximally-defended self.
    assert compute_self_fog(prot) > 0.5
    # All divergences are positive (favorable-only in MVP).
    assert all(d > 0 for d in axis_divergences(prot).values())


def test_clear_eyed_protagonist_stays_near_truth() -> None:
    # High mental stability, no coping, clean conscience → D ~ 0 → belief
    # tracks truth → near-zero fog even after a full life.
    w = _world()
    prot = w.protagonist()
    prot.health.stress_load = 0.1
    prot.health.mental_stability = 100.0
    prot.karma = 0.0
    prot.habituation = {"kindness": 5}
    agent = FogOfSelfAgent()
    for yr in range(2025, 2065):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    assert compute_self_fog(prot) < 0.05


def test_defensiveness_rises_with_frailty_coping_and_guilt() -> None:
    clear = _world().protagonist()
    clear.health.mental_stability = 100.0
    clear.karma = 50.0
    deluded = _world().protagonist()
    _make_deluded(deluded)
    assert compute_defensiveness(deluded) > compute_defensiveness(clear)
    assert 0.0 <= compute_defensiveness(clear) <= 1.0
    assert 0.0 <= compute_defensiveness(deluded) <= 1.0


# ---- isolation (the SSOT guarantee) --------------------------------------

def test_agent_never_mutates_truth_ledgers() -> None:
    w = _world()
    prot = w.protagonist()
    _make_deluded(prot)
    before = {
        "habituation": dict(prot.habituation),
        "psyche": dict(prot.psyche),
        "karma": prot.karma,
        "stress_load": prot.health.stress_load,
        "mental_stability": prot.health.mental_stability,
        "coping_traits": list(prot.coping_traits),
    }
    agent = FogOfSelfAgent()
    for yr in range(2025, 2040):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    # Belief moved...
    assert prot.self_image != {}
    # ...but not one truth ledger changed.
    assert dict(prot.habituation) == before["habituation"]
    assert dict(prot.psyche) == before["psyche"]
    assert prot.karma == before["karma"]
    assert prot.health.stress_load == before["stress_load"]
    assert prot.health.mental_stability == before["mental_stability"]
    assert list(prot.coping_traits) == before["coping_traits"]


def test_agent_emits_no_events() -> None:
    w = _world()
    _make_deluded(w.protagonist())
    assert FogOfSelfAgent().tick(w, 2025, _factory(w)) == []


# ---- determinism ----------------------------------------------------------

def test_self_image_is_deterministic() -> None:
    def run():
        w = _world(seed=7)
        prot = w.protagonist()
        _make_deluded(prot)
        agent = FogOfSelfAgent()
        for yr in range(2025, 2050):
            w.current_year = yr
            agent.tick(w, yr, _factory(w))
        return prot.self_image
    assert run() == run()


# ==========================================================================
# Step 2 — the three mechanical consequences.
# ==========================================================================
from aetherweave.agents.inner_voice import _WARNING_VOICES, summon_council
from aetherweave.agents.memory import MemoryAgent
from aetherweave.agents.therapy_agent import TherapyAgent
from aetherweave.models.state import Memory


# ---- (a) therapy gate reads FELT, not true, state ------------------------

def _truly_stressed(self_image: dict | None) -> WorldState:
    w = _world()
    p = w.protagonist()
    p.health.stress_load = 0.55          # truly over the 0.5 gate
    p.health.mental_stability = 60.0
    p.traits.openness = 2.0              # high uptake prob when gate is open
    p.traits.conscientiousness = 2.0
    if self_image is not None:
        p.self_image = self_image
    return w


def test_clear_eyed_stressed_protagonist_seeks_therapy() -> None:
    # No self-delusion → felt stress == true stress (0.55 > gate) → the gate
    # is open and, over many years, therapy fires at least once.
    w = _truly_stressed(self_image=None)
    hits = 0
    for yr in range(2025, 2075):
        w.current_year = yr
        hits += len(TherapyAgent().tick(w, yr, _factory(w)))
    assert hits >= 1


def test_self_deluded_protagonist_skips_therapy() -> None:
    # Same true stress, but the protagonist over-believes their control. Felt
    # stress drops below the gate and felt stability rises above it → the
    # gate stays SHUT every year → they never seek help.
    w = _truly_stressed(self_image={"warmth": 0.8, "control": 0.98, "virtue": 0.8})
    hits = 0
    for yr in range(2025, 2075):
        w.current_year = yr
        hits += len(TherapyAgent().tick(w, yr, _factory(w)))
    assert hits == 0


def test_therapy_gate_unchanged_without_self_image() -> None:
    # Backward-compat: a blank self_image means zero control-delusion, so the
    # felt-state gate is identical to the un-fogged baseline.
    from aetherweave.agents.fog_of_self import axis_divergences
    p = _truly_stressed(self_image=None).protagonist()
    assert axis_divergences(p)["control"] == 0.0


# ---- (b) biased recall (rosy retrospection) ------------------------------

def _spread_world() -> WorldState:
    w = _world(year=2030)
    w.protagonist().memories = [
        Memory(year=2010, text="a triumph", salience=1.5, valence=0.8, tags=[]),
        Memory(year=2010, text="a humiliation", salience=1.6, valence=-0.8, tags=[]),
        Memory(year=2005, text="a dull tuesday", salience=1.0, valence=0.0, tags=[]),
    ]
    return w


def test_fog_biases_recall_toward_the_flattering() -> None:
    w = _spread_world()
    ma = MemoryAgent()
    # Without fog the more-salient humiliation leads.
    clear = [m.text for m in ma.recall_ranked(w, max_items=3, distortion=0.0)]
    assert clear[0] == "a humiliation"
    # Under fog the triumph rises above it — rosy retrospection.
    fogged = [m.text for m in ma.recall_ranked(w, max_items=3, distortion=0.9)]
    assert fogged[0] == "a triumph"
    # ...but the dark memory is NEVER erased — content stays real & reachable.
    assert "a humiliation" in fogged
    assert len(w.protagonist().memories) == 3


def test_undistorted_recall_matches_default() -> None:
    # distortion=0.0 must be byte-identical to the un-fogged default call.
    w = _spread_world()
    ma = MemoryAgent()
    default = [(m.year, m.text) for m in ma.recall_ranked(w, max_items=3)]
    zero = [(m.year, m.text) for m in ma.recall_ranked(w, max_items=3, distortion=0.0)]
    assert default == zero


# ---- (c) muted inner voice (limited psyche access) -----------------------

def _alarmed_world() -> WorldState:
    w = _world(year=2030)
    p = w.protagonist()
    p.emotions.sadness = 0.9   # undertow
    p.emotions.fear = 0.8      # dread
    p.emotions.joy = 0.4       # light
    p.traits.ambition = 1.5    # climber (not a warning voice)
    return w


def test_fog_mutes_the_alarm_voices() -> None:
    w = _alarmed_world()
    clear = summon_council(w, 2030, fog=0.0)
    fogged = summon_council(w, 2030, fog=0.7)
    # Un-fogged, an alarm leads the council.
    assert clear[0].voice_id in _WARNING_VOICES
    # Fogged, a non-warning voice leads — the alarms have sunk.
    assert fogged[0].voice_id not in _WARNING_VOICES
    # Each warning voice is quieter under fog than it truly is.
    clear_i = {v.voice_id: v.intensity for v in clear}
    fogged_i = {v.voice_id: v.intensity for v in fogged}
    for vid in _WARNING_VOICES & set(clear_i) & set(fogged_i):
        assert fogged_i[vid] < clear_i[vid], vid


def test_council_with_zero_fog_is_the_truth_path() -> None:
    # The InnerVoiceAgent tallies via summon_council(world, year) — fog
    # defaults to 0. That path MUST be identical to an explicit fog=0, so
    # perception can never leak into the psyche ledger.
    w = _alarmed_world()
    default = [(v.voice_id, round(v.intensity, 6)) for v in summon_council(w, 2030)]
    zero = [(v.voice_id, round(v.intensity, 6)) for v in summon_council(w, 2030, fog=0.0)]
    assert default == zero
