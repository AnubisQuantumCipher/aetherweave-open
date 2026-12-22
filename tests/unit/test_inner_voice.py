"""Unit tests for the Inner-Voice Council (the Disco-Elysium move)."""
from __future__ import annotations

from aetherweave.agents.inner_voice import (
    InnerVoiceAgent,
    dominant_psyche_register,
    dominant_psyche_voice,
    register_of,
    rotate_line,
    summon_council,
)
from aetherweave.models import (
    Ancestor,
    Character,
    Relationship,
    TraitVector,
    WorldHistory,
    WorldState,
)


def _factory(ws):
    from aetherweave.utils.rng import make_rng
    return lambda c: make_rng(ws.seed, ws.current_year, c)


def _world(seed=1, year=2025, **trait_kw):
    prot = Character(
        id="p", name="P", birth_year=1990, is_protagonist=True,
        traits=TraitVector(**trait_kw),
    )
    return WorldState(seed=seed, current_year=year, protagonist_id="p", characters={"p": prot})


# ---------------------------------------------------------------------- #
# Voice derivation per source                                            #
# ---------------------------------------------------------------------- #


def test_ambition_summons_the_climber() -> None:
    w = _world(ambition=1.8)
    ids = {v.voice_id for v in summon_council(w)}
    assert "climber" in ids


def test_high_fear_summons_dread() -> None:
    w = _world()
    w.protagonist().emotions.apply_delta({"fear": 0.8})
    council = summon_council(w)
    dread = next((v for v in council if v.voice_id == "dread"), None)
    assert dread is not None
    assert dread.register == "anxious"
    assert dread.stance == "caution"
    assert dread.line


def test_coping_trait_summons_its_voice() -> None:
    w = _world()
    w.protagonist().coping_traits = ["drunkard"]
    ids = {v.voice_id for v in summon_council(w)}
    assert "bottle" in ids


def test_old_blood_summons_the_blood() -> None:
    w = _world()
    w.world_history = WorldHistory(
        founding_year=1875, depth_years=120, lineage_notability=0.9,
        ancestry=[Ancestor(id="a", name="N", generation=2, occupation="x",
                            notable=True, linked_figure_id="f")],
    )
    blood = next((v for v in summon_council(w) if v.voice_id == "blood"), None)
    assert blood is not None
    assert blood.register == "haunted"


def test_dead_loved_one_summons_a_ghost() -> None:
    w = _world()
    w.characters["mom"] = Character(id="mom", name="Mom", birth_year=1950, death_year=2010)
    w.graph.upsert(Relationship(from_id="p", to_id="mom", affection=80.0, salience=3.0))
    ids = {v.voice_id for v in summon_council(w)}
    assert "ghost" in ids


def test_quiet_neutral_protagonist_has_few_or_no_voices() -> None:
    w = _world()  # all traits 0, no emotion, no coping
    council = summon_council(w)
    # A flat, calm protagonist hears little — that's the point.
    assert len(council) <= 1


# ---------------------------------------------------------------------- #
# Council ordering + determinism                                        #
# ---------------------------------------------------------------------- #


def test_council_sorted_by_intensity_desc() -> None:
    w = _world(ambition=2.0, neuroticism=1.0)
    w.protagonist().emotions.apply_delta({"fear": 0.95})
    council = summon_council(w)
    intensities = [v.intensity for v in council]
    assert intensities == sorted(intensities, reverse=True)


def test_summon_is_deterministic() -> None:
    w1 = _world(seed=7, ambition=1.5)
    w2 = _world(seed=7, ambition=1.5)
    w1.protagonist().emotions.apply_delta({"sadness": 0.6})
    w2.protagonist().emotions.apply_delta({"sadness": 0.6})
    a = [(v.voice_id, v.line) for v in summon_council(w1)]
    b = [(v.voice_id, v.line) for v in summon_council(w2)]
    assert a == b


def test_registers_are_known() -> None:
    valid = {"driven", "anxious", "wild", "warm", "withdrawn", "rooted", "haunted"}
    w = _world(ambition=2.0, neuroticism=2.0, risk_tolerance=2.0, agreeableness=2.0, traditionalism=2.0)
    w.protagonist().emotions.apply_delta({"sadness": 0.9, "joy": 0.9})
    for v in summon_council(w):
        assert v.register in valid


# ---------------------------------------------------------------------- #
# Agent: psyche tally + reckoning                                       #
# ---------------------------------------------------------------------- #


def test_agent_tallies_loudest_voice_into_psyche() -> None:
    w = _world(seed=2, ambition=2.0)
    agent = InnerVoiceAgent()
    for yr in range(2025, 2030):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    # Climber (ambition) should be the loudest each year → dominant.
    vid, count = dominant_psyche_voice(w.protagonist().psyche)
    assert vid == "climber"
    assert count == 5
    assert dominant_psyche_register(w.protagonist().psyche) == "driven"


def test_opposed_loud_voices_emit_a_reckoning() -> None:
    """A loud urge (Climber) vs a loud caution (Dread) → inner reckoning.
    Set fear directly: a single apply_delta caps at 0.5 (the per-delta
    cap); accumulated dread (which happens across years in real play)
    is what clears the conflict floor."""
    w = _world(seed=4, ambition=2.0)
    w.protagonist().emotions.fear = 0.95  # accumulated, loud caution
    agent = InnerVoiceAgent()
    events = agent.tick(w, 2025, _factory(w))
    reck = [e for e in events if "inner_reckoning" in e.tags]
    assert len(reck) == 1
    assert reck[0].origin == "agent:inner_voice"


def test_reckoning_respects_cooldown() -> None:
    w = _world(seed=4, ambition=2.0)
    agent = InnerVoiceAgent()
    reck_years = []
    for yr in range(2025, 2035):
        w.current_year = yr
        # Keep fear high so a conflict is always available.
        w.protagonist().emotions.fear = 0.95
        for e in agent.tick(w, yr, _factory(w)):
            if "inner_reckoning" in e.tags:
                reck_years.append(yr)
    # Cooldown is 4 years → at most one reckoning per 4-year window.
    for i in range(1, len(reck_years)):
        assert reck_years[i] - reck_years[i - 1] >= 4


def test_empty_psyche_dominant_is_none() -> None:
    assert dominant_psyche_voice({}) == ("none", 0)
    assert dominant_psyche_register({}) == "none"


def test_register_of_maps_all_voices() -> None:
    for vid in ("climber", "dread", "bottle", "blood", "ghost", "light", "root"):
        assert register_of(vid) in {
            "driven", "anxious", "wild", "warm", "withdrawn", "rooted", "haunted"
        }


# ---- line-replay stabilization -------------------------------------------

def test_rotate_line_avoids_recent_and_is_deterministic() -> None:
    w = _world(seed=42, ambition=2.0)
    # With no constraint, rotate_line == the hash-default line.
    base = rotate_line(w, 2030, "climber", set())
    assert base and rotate_line(w, 2030, "climber", set()) == base  # deterministic
    # Asked to avoid that line, it returns a different real line from the pool.
    alt = rotate_line(w, 2030, "climber", {base.lower()})
    assert alt != base
    from aetherweave.agents.inner_voice import _VOICE_LINES
    assert alt in _VOICE_LINES["climber"][2]


def test_inner_voice_beats_do_not_stutter() -> None:
    # A long-dominant voice must not repeat its line within the dedup window
    # (the replay-stabilization guarantee — pools hold 6, window is 5).
    import re

    from aetherweave.agents.narrative_weaver import NarrativeWeaver
    from aetherweave.simulation import create_initial_world, default_director

    for seed in (42, 7, 1, 100, 1729):
        w = create_initial_world(seed=seed)
        d = default_director(w)
        nw = NarrativeWeaver()
        beats: list[str] = []
        for _ in range(60):
            r = d.run_year()
            txt = nw.templated_narrate(w, w.current_year, r.events, None)
            beats += re.findall(r"“([^”]+)”", txt)
            if r.death_occurred:
                break
        # No line repeats within any 5-beat window.
        for i in range(len(beats)):
            window = beats[i + 1 : i + 6]
            assert beats[i] not in window, f"seed={seed}: stutter at beat {i}: {beats[i]!r}"
