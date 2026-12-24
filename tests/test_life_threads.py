"""Read-only Life Threads projection using actual existing authoritative actions."""
import pytest
from test_shared_ambition_integration import ordinary_adult, BASE, api, Session
from aetherweave.simulation import shared_ambitions, year_plan


def agreed(payload):
    api.current.set(Session.model_validate_json(payload))
    before = api.current.get()
    preview = api.preview_shared_ambition(**BASE)
    assert preview["response"] == "accept"
    assert api.shared_ambition_status().get("life_thread") is None
    assert api.current.get().payloads() == before.payloads()
    with pytest.raises(ValueError):
        api.shared_ambition_propose(before.revision, **BASE, offer_digest="0"*64)
    assert api.current.get().payloads() == before.payloads()
    api.shared_ambition_propose(before.revision, **BASE, offer_digest=preview["offer_digest"])
    return api.current.get().payloads()[0]


def test_life_thread_cross_channel_rejoin_and_choice_divergence(ordinary_adult):
    token = api.current.set(Session())
    try:
        initial = agreed(ordinary_adult)
        original = api.current.get().payloads()
        a = api.shared_ambition_status()["life_thread"]
        assert a == api.voice_plan()["life_thread"]
        assert a["callback"]["kind"] == "terms" and a["last_measurement"] is None
        assert a["origin_event_index"] < len(api.current.get().world.event_log)
        assert a["next_reads"] and api.current.get().payloads() == original
        outcomes = []
        for choice in ("financial_focus", "restore_balance"):
            api.current.set(Session.model_validate_json(initial))
            state = api.current.get()
            assert choice in {c["id"] for c in year_plan.describe(state.world)["choices"]}
            api.play_planned_year(state.revision, choice)
            restored = api.current.get().payloads()
            status = api.shared_ambition_status()["life_thread"]
            assert status["thread_id"] == a["thread_id"]
            assert status["callback"]["kind"] == "measurement"
            world = api.current.get().world
            assert world.event_log[status["callback"]["event_index"]].origin == "rule:shared_ambition"
            assert status["annual_observation"]["plan_id"] == choice
            assert world.event_log[status["annual_observation"]["event_index"]].actor_id == world.protagonist_id
            for _ in range(3):
                assert api.voice_plan()["life_thread"] == status
                assert api.voice_plan(objective="home_savings", constraint="protect_stress")["life_thread"] == status
                assert api.shared_ambition_status()["life_thread"] == status
            assert api.current.get().payloads() == restored
            api.current.set(Session.model_validate_json(restored[0]))
            assert api.shared_ambition_status()["life_thread"] == status
            assert api.current.get().payloads() == restored
            assert not shared_ambitions.life_thread(world,1000)["next_reads"]
            assert not shared_ambitions.life_thread(world, state.revision, blocked=True)["next_reads"]
            outcomes.append(status["annual_observation"]["observed"])
        assert outcomes[0] != outcomes[1]
    finally:
        api.current.reset(token)


def test_counter_withdraw_and_bad_receipt(ordinary_adult):
    token = api.current.set(Session.model_validate_json(ordinary_adult))
    try:
        before = api.current.get()
        terms = {**BASE, "participant_target_cents": 10000000}
        preview = api.preview_shared_ambition(**terms)
        assert preview["response"] == "counter"
        assert api.shared_ambition_status().get("life_thread") is None
        assert api.current.get().payloads() == before.payloads()
        api.shared_ambition_propose(before.revision, **terms, offer_digest=preview["offer_digest"])
        state = api.current.get()
        thread = api.shared_ambition_status()["life_thread"]
        assert thread["status"] == "countered" and thread["next_reads"] == []
        assert "No mutual agreement" in thread["spoken_summary"]
        bad = state.world.model_copy(deep=True)
        bad.event_log[thread["callback"]["event_index"]].origin = "rule:fake"
        with pytest.raises(ValueError):
            shared_ambitions.life_thread(bad, state.revision)
        api.shared_ambition_decide(state.revision, "withdraw",thread["terms_digest"])
        closed = api.shared_ambition_status()["life_thread"]
        assert closed["status"] == "withdrawn" and closed["callback"]["kind"] == "closure"
        assert not closed["next_reads"] and closed["thread_id"] == thread["thread_id"]
        assert "life_thread" not in api.voice_plan()
        closed_world = api.current.get().world.model_copy(deep=True)
        closed_world.protagonist_id = closed["participant_id"]
        assert shared_ambitions.life_thread(closed_world, state.revision) is None
    finally:
        api.current.reset(token)


def test_confirmed_guardrail_and_change(ordinary_adult):
    token=api.current.set(Session.model_validate_json(ordinary_adult))
    try:
        before=api.current.get().payloads()
        args={**BASE,"guardrail":"protect_stress"}
        p=api.preview_shared_ambition(**args)
        old=api.preview_shared_ambition(**BASE)
        assert old["terms_digest"]!=p["terms_digest"] and "guardrail" not in old["terms"]
        with pytest.raises(ValueError):
            api.shared_ambition_propose(api.current.get().revision,**BASE,offer_digest=p["offer_digest"])
        assert api.current.get().payloads()==before
        api.shared_ambition_propose(api.current.get().revision,**args,offer_digest=p["offer_digest"])
        initial=api.current.get().payloads()
        r=api.voice_plan()["life_thread"];assert r["guardrail"]["confirmed"]=="protect_stress"
        assert r["guardrail"]["observation"]["met_in_measured_year"] is None
        assert r["next_reads"][0]["arguments"]=={"objective":"home_savings","constraint":"protect_stress"}
        for choice in ("financial_focus","restore_balance"):
            api.current.set(Session.model_validate_json(initial[0]))
            api.play_planned_year(api.current.get().revision,choice)
            x=api.shared_ambition_status()["life_thread"];obs=x["guardrail"]["observation"]
            assert obs["metric"]=="stress" and obs["event_index"]==x["annual_observation"]["event_index"]
            assert obs["met_in_measured_year"]==(obs["delta"]<=0) and x==api.voice_plan()["life_thread"]
            state=api.current.get().payloads();api.current.set(Session.model_validate_json(state[0]))
            assert api.current.get().payloads()==state
        api.current.set(Session.model_validate_json(initial[0]))
        change={**BASE,"protagonist_target_cents":BASE["protagonist_target_cents"]+1}
        assert api.preview_shared_ambition(**change)["terms"]["guardrail"]=="protect_stress"
        revised={**change,"guardrail":"protect_savings"};p=api.preview_shared_ambition(**revised)
        api.shared_ambition_propose(api.current.get().revision,**revised,offer_digest=p["offer_digest"])
        x=api.shared_ambition_status()["life_thread"]
        assert x["thread_id"]==r["thread_id"] and x["guardrail"]["confirmed"]=="protect_savings"
        assert x["next_reads"][0]["arguments"]=={"objective":"career","constraint":"protect_savings"}
        cleared={**change,"guardrail":""};p=api.preview_shared_ambition(**cleared)
        assert "guardrail" not in p["terms"]
        api.shared_ambition_propose(api.current.get().revision,**cleared,offer_digest=p["offer_digest"])
        assert api.shared_ambition_status()["life_thread"]["guardrail"] is None
    finally:api.current.reset(token)


def test_guardrail_counter_tamper_and_restart(ordinary_adult):
    token=api.current.set(Session.model_validate_json(ordinary_adult))
    try:
        args={**BASE,"participant_target_cents":10000000,"guardrail":"protect_stress"}
        p=api.preview_shared_ambition(**args);assert p["response"]=="counter" and p["counter"]["guardrail"]=="protect_stress"
        api.shared_ambition_propose(api.current.get().revision,**args,offer_digest=p["offer_digest"])
        r=api.shared_ambition_status()["life_thread"];assert r["guardrail"]["confirmed"] is None and not r["next_reads"]
        before=api.current.get().payloads()
        with pytest.raises(ValueError):
            api.shared_ambition_decide(api.current.get().revision,"confirm_counter",p["terms_digest"])
        assert api.current.get().payloads()==before
        api.shared_ambition_decide(api.current.get().revision,"confirm_counter",r["terms_digest"])
        assert api.shared_ambition_status()["life_thread"]["guardrail"]["confirmed"]=="protect_stress"
        bad=api.current.get().world.model_dump();bad["shared_ambition"]["terms_history"][-1]["terms"]["guardrail"]="protect_savings"
        from aetherweave.models import WorldState
        with pytest.raises(ValueError):WorldState.model_validate(bad)
        saved=api.current.get().payloads();api.current.set(Session.model_validate_json(saved[0]))
        assert api.current.get().payloads()==saved
    finally:api.current.reset(token)
