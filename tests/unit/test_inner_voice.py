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


def test_corrected_sparse_voice_receipts_never_stutter_or_mutate_on_reads():
    from aetherweave.agents.inner_voice import annual_voice_sentence, record_annual_voice
    from aetherweave.agents.narrative_weaver import NarrativeWeaver
    w=_world(seed=42,ambition=2.0);w.schema_version=2
    before=w.model_dump_json()
    assert "inner_voice_rotation" not in before
    assert WorldState.model_validate_json(before).model_dump_json()==before
    # Calendar differences are deliberately multiples of six: old calendar
    # rotation repeats the exact same line whenever the voice comes back.
    heard=[]
    for year in range(2025,2062):
        w.current_year=year
        audible=(year-2025)%6==0
        w.protagonist().traits.ambition=2.0 if audible else 0.0
        record_annual_voice(w,year)
        known,text=annual_voice_sentence(w,year)
        assert known and bool(text)==audible
        if text:heard.append(text)
        w.current_year=year+1
        raw=w.model_dump_json()
        # The post-turn read often supplies the already incremented year;
        # it must render the just-committed beat, not skip ahead.
        for _ in range(3):
            assert NarrativeWeaver()._inner_voice_sentence(w,w.current_year)==text
        assert w.model_dump_json()==raw
        w=WorldState.model_validate_json(raw)
        assert NarrativeWeaver()._inner_voice_sentence(w,w.current_year)==text
        assert len(w.inner_voice_rotation.recent)<=6
    assert len(heard)==7
    assert len(set(heard[:6]))==6 and len(set(heard[1:]))==6


def test_corrected_director_recreation_preserves_actual_voice_and_checkpoint():
    from aetherweave.agents.narrative_weaver import NarrativeWeaver
    from aetherweave.simulation import create_initial_world,default_director
    import re
    first=create_initial_world(seed=42,canonical_money=True)
    second=WorldState.model_validate_json(first.model_dump_json())
    uninterrupted=default_director(first)
    for _ in range(15):
        r1=uninterrupted.run_year()
        r2=default_director(second).run_year()
        assert re.findall(r"“([^”]+)”",r1.narrative)==re.findall(r"“([^”]+)”",r2.narrative)
        assert first.model_dump_json()==second.model_dump_json()
        assert NarrativeWeaver()._inner_voice_sentence(first,first.current_year)==NarrativeWeaver()._inner_voice_sentence(second,second.current_year)
        if r1.death_occurred:
            break
        second=WorldState.model_validate_json(second.model_dump_json())


def test_inner_voice_rotation_snapshot_rejects_forged_owner_duplicate_future_and_bad_index():
    import json
    import pytest
    from aetherweave.agents.inner_voice import record_annual_voice
    w=_world(ambition=2.0);w.schema_version=2
    record_annual_voice(w,w.current_year)
    w.current_year+=1
    raw=w.model_dump_json()
    for defect in ("owner","duplicate","future","current_year","index","schema","unknown_voice"):
        payload=json.loads(raw)
        receipt=payload["inner_voice_rotation"]
        if defect=="owner":receipt["owner_id"]="unknown"
        elif defect=="duplicate":
            receipt["recent"].append(dict(receipt["recent"][0]))
        elif defect=="future":receipt["last_year"]=w.current_year+1
        elif defect=="current_year":receipt["last_year"]=w.current_year
        elif defect=="index":receipt["recent"][0]["line_index"]=6
        elif defect=="schema":payload["schema_version"]=1
        else:receipt["recent"][0]["voice_id"]="forged"
        with pytest.raises(ValueError):WorldState.model_validate_json(json.dumps(payload))


def test_voice_receipt_is_annual_only_and_exact_candidate_replay():
    import pytest
    from aetherweave.agents.inner_voice import record_annual_voice
    from aetherweave.simulation.lifecycle_contract import verify_lifecycle_transition
    before=_world(ambition=2.0);before.schema_version=2
    after=before.model_copy(deep=True)
    record_annual_voice(after,before.current_year)
    after.current_year+=1
    verify_lifecycle_transition(before,after,"play_one_year")
    bad=after.model_copy(deep=True)
    bad.inner_voice_rotation=None
    with pytest.raises(ValueError,match="Annual inner-voice"):
        verify_lifecycle_transition(before,bad,"play_one_year")
    tampered=after.model_copy(deep=True)
    receipt=tampered.inner_voice_rotation
    beat=receipt.recent[0]
    wrong=beat.model_copy(update={"line_index":(beat.line_index+1)%6})
    tampered.inner_voice_rotation=receipt.model_copy(update={"recent":[wrong]})
    with pytest.raises(ValueError,match="Annual inner-voice"):
        verify_lifecycle_transition(before,tampered,"play_one_year")
    with pytest.raises(ValueError,match="Same-year action changed"):
        verify_lifecycle_transition(after,tampered,"relationship_interact")
    verify_lifecycle_transition(after,after.model_copy(deep=True),"relationship_interact")



def test_voice_receipt_retains_long_real_lineage_identifier():
    from aetherweave.agents.inner_voice import record_annual_voice
    # Child IDs carry ancestor IDs recursively. The receipt must not introduce
    # a lower independent identity limit than long bounded generations.
    cid="prot_42"
    for year in range(2010,2410,40):
        cid=f"child_{year}_0_{cid}"
    assert len(cid)>128
    p=Character(id=cid,name="Heir",birth_year=2400,is_protagonist=True,
                traits=TraitVector(ambition=2.0))
    w=WorldState(seed=42,current_year=2420,protagonist_id=cid,characters={cid:p},schema_version=2)
    record_annual_voice(w,2420)
    w.current_year+=1
    assert WorldState.model_validate_json(w.model_dump_json()).inner_voice_rotation.owner_id==cid
