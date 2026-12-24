"""Disposable simulations and actual stdio. Never use the player's save."""

import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from aetherweave.models import Character, WorldState
from aetherweave.models.location import Location
from aetherweave.models.relationships import Relationship
from aetherweave.simulation import everyday_agency as a, shared_journeys as trips
from aetherweave.simulation import relationship_journey as j, living_relationships as social
from test_everyday_agency_v024 import fixture, execute, step
from test_shared_journeys_v024 import fixture as pair, travel


def test_finance_calendar_training_replay():
    w = fixture()
    raw = w.model_dump_json()
    actions = [
        dict(step("set_limit", amount_cents=7000), day=20),
        step("course", "kitchen", 240),
        step("pay_bill", "communications", amount_cents=2000),
    ]
    q = a.preview(w, actions, 4500)
    assert q["activity_day"] == 20 and raw == w.model_dump_json()
    with pytest.raises(ValueError):
        a.decide(w, [{**actions[0], "day": 21}, *actions[1:]], 4500, q["offer_digest"])
    assert w.model_dump_json() == raw
    execute(w, actions, 4500)
    raw = w.model_dump_json()
    for bad in (
        [step("course", "kitchen", 240), step("pay_bill", "communications", amount_cents=1)],
        [step("pay_bill", "communications", amount_cents=2501)],
        [dict(step("rest"), day=20)],
        [dict(step("rest"), day=True)],
        [step("pretend_promotion")],
    ):
        with pytest.raises(ValueError):
            a.preview(w, bad, 20000)
        assert raw == w.model_dump_json()
    q, _ = execute(w, [step("course", "kitchen", 240), step("project", "mentoring")], 2500)
    assert q["outcomes"][0]["impacts"]["certified"] == 1
    assert q["outcomes"][1]["impacts"]["performance_delta"] > 0
    c = a.status(w)["contracts"]
    assert (
        c["plan_spending_cents"] == 7000 and c["invoice_remaining_cents"]["communications"] == 2500
    )
    w.current_year += 1
    assert a.status(w)["contracts"]["plan_limit_cents"] is None
    execute(w, [step("appointment", "counselling")], 3500)
    w.event_log[2].impacts["certified"] = 1.0
    with pytest.raises(ValueError):
        a.validate_committed_world(w)


def test_household_divorce_archived_evidence_and_fresh_consent():
    w = pair()
    w.locations["port"] = Location(id="port", name="Port")
    w.protagonist().finances.post("liquid_savings", credit=4_000_000)
    w.current_year += 1
    social.interact(w, "n", "appreciate")
    j.decide(
        w, "n", "commit_relationship", j.preview(w, "n", "commit_relationship")["offer_digest"]
    )
    assert travel(w)[0]["response"] == "accept"
    with pytest.raises(ValueError):
        a.preview(w, [step("wedding", "n")], 0)
    trips.decide_proposal(w, "n", trips.preview_proposal(w, "n")["offer_digest"])
    w.characters["n"].health.stress_load = 0.8
    assert a.preview(w, [step("wedding", "n")], 0)["outcomes"][0]["impacts"]["accepted"] == 0
    w.characters["n"].health.stress_load = 0.2
    actions = [
        step("buy_title", "port", 90),
        step("move_home", "port", 120),
        step("wedding", "n"),
        step("share_home", "n"),
    ]
    w.characters["n"].values_alignment["freedom"] = 0.95
    preview = a.preview(w, actions, 3_040_000)
    assert [x["response"] for x in preview["outcomes"][2:]] == ["accept", "decline"]
    assert w.characters["n"].location_id != "port"
    w.characters["n"].values_alignment["freedom"] = 0.5
    q, _ = execute(w, actions, 3_040_000)
    assert q["activity_day"] == 31
    assert w.protagonist().location_id == w.characters["n"].location_id == "port"
    assert a.status(w)["contracts"]["housemate_id"] == "n"
    assert trips.status(w)["engagement"] is None
    before = w.model_copy(deep=True)
    q = j.preview(w, "n", "withdraw")
    assert q["divorce"]
    j.decide(w, "n", "withdraw", q["offer_digest"])
    j.verify_journey_transition(before, w, "relationship_journey_decide")
    assert a.status(w)["contracts"]["spouse_id"] is None
    assert a.status(w)["contracts"]["housemate_id"] is None
    assert "port" in a.status(w)["contracts"]["titles_by_location_event"]
    w.characters["other"] = Character(id="other", name="River", birth_year=1977)
    for x, y in [("p", "other"), ("other", "p")]:
        w.graph.upsert(
            Relationship(from_id=x, to_id=y, trust=80.0, affection=60.0, last_interact_year=2001)
        )
    social.interact(w, "other", "appreciate")
    before = w.model_copy(deep=True)
    j.decide(w, "other", "invite_date", j.preview(w, "other", "invite_date")["offer_digest"])
    j.verify_journey_transition(before, w, "relationship_journey_decide")
    j.verify_journey_persistence(before, w)
    w = WorldState.model_validate_json(w.model_dump_json())
    assert w.closed_journeys == [before.relationship_journey]
    assert w.relationship_journey.status == "dating" and trips.status(w)["engagement"] is None
    a.validate_committed_world(w)
    w.closed_journeys.clear()
    with pytest.raises(ValueError):
        j.validate_world(w)


def test_care_acceptance_refusal_and_late_rollback():
    w = pair(False)
    npc = w.characters["n"]
    npc.health.stress_load = 0.5
    raw = w.model_dump_json()
    with pytest.raises(ValueError):
        a.preview(w, [step("care_visit", "n"), step("move_home", "unknown", 120)], 40000)
    assert raw == w.model_dump_json()
    execute(w, [step("care_visit", "n")])
    assert w.characters["n"].health.stress_load == pytest.approx(0.495)
    w.graph.get("n", "p").trust = 0.0
    q, _ = execute(w, [step("care_visit", "n")])
    assert q["outcomes"][0]["impacts"]["accepted"] == 0.0
    assert w.characters["n"].health.stress_load == pytest.approx(0.495)


@pytest.mark.asyncio
async def test_word_is_bond_stdio_restart(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = {
        **os.environ,
        "HOME": str(tmp_path),
        "XDG_DATA_HOME": str(tmp_path),
        "PYTHONPATH": str(root / "src"),
        "AETHERWEAVE_ALPHA_DB": str(tmp_path / "campaign.sqlite"),
    }
    for key in ("AETHERWEAVE_MCP_READ_ONLY", "AETHERWEAVE_MCP_LEGACY_CARD"):
        env.pop(key, None)
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(root / "integrations/chatgpt/server.py")],
        cwd=tmp_path,
        env=env,
    )
    for restart in (False, True):
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()

            async def call(name, **kwargs):
                r = await client.call_tool(name, kwargs)
                assert not r.isError, str(r.content)[:500]
                return r.structuredContent

            if restart:
                assert (await call("show_life_card"))["revision"] == card["revision"]
                c = (await call("life_action_catalog"))["kinds"][0]["availability"]["contracts"]
                assert c["course_minutes"]["kitchen"] == 480 and c["plan_spending_cents"] == 10500
                assert c["invoice_remaining_cents"]["utilities"] == 10000
                assert (await client.call_tool("life_action_decide", write)).isError
                continue
            card = await call("start_life", seed=1)
            for _ in range(13):
                card = await call("play_one_year", revision=card["revision"], choice_id="drift")
            card = await call(
                "play_planned_year", revision=card["revision"], plan_id="financial_focus"
            )
            plans = [
                [
                    dict(step("set_limit", amount_cents=10500), day=50),
                    step("course", "kitchen", 240),
                    step("appointment", "counselling"),
                    step("pay_bill", "utilities", amount_cents=2000),
                ],
                [step("course", "kitchen", 240), step("care_visit", "peer_2008_0")],
            ]
            for actions in plans:
                args = dict(kind="everyday", parameters=dict(actions=actions, budget_cents=10500))
                q = await call("preview_life_action", **args)
                write = dict(**args, revision=card["revision"], offer_digest=q["offer_digest"])
                assert (
                    await client.call_tool(
                        "life_action_decide", {**write, "offer_digest": "0" * 64}
                    )
                ).isError
                card = await call("life_action_decide", **write)
                assert card["life_action_receipt"]["impacts"]["spent_cents"] == q["quoted_cents"]
                print("campaign", card["year"], card["revision"], q["activity_day"], q["outcomes"])


@pytest.mark.asyncio
async def test_stdio_new_partner_and_home(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = {
        **os.environ,
        "HOME": str(tmp_path),
        "XDG_DATA_HOME": str(tmp_path),
        "PYTHONPATH": str(root / "src"),
        "AETHERWEAVE_ALPHA_DB": str(tmp_path / "campaign.sqlite"),
    }
    for key in ("AETHERWEAVE_MCP_READ_ONLY", "AETHERWEAVE_MCP_LEGACY_CARD"):
        env.pop(key, None)
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(root / "integrations/chatgpt/server.py")],
        cwd=tmp_path,
        env=env,
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()

        async def call(name, **kwargs):
            r = await client.call_tool(name, kwargs)
            assert not r.isError, str(r.content)[:500]
            return r.structuredContent

        card = await call("start_life", seed=1)
        for _ in range(13):
            card = await call("play_one_year", revision=card["revision"], choice_id="drift")
        first = "peer_2008_0"
        card = await call(
            "relationship_interact",
            revision=card["revision"],
            target_id=first,
            action="appreciate",
            evidence=None,
        )

        async def journey(card, person, action):
            args = dict(target_id=person, step=action)
            q = await call("preview_relationship_journey", **args)
            print("relationship", card["year"], person, action, q["response"])
            assert q["response"] == ("withdraw" if action == "withdraw" else "accept")
            return await call(
                "relationship_journey_decide",
                revision=card["revision"],
                offer_digest=q["offer_digest"],
                **args,
            )

        card = await journey(card, first, "invite_date")
        card = await journey(card, first, "withdraw")
        status = await call("relationship_journey_status")
        eligible = [c["id"] for c in status["invitation_contacts"] if c["eligible"]]
        print("eligible", eligible)
        assert eligible and first not in eligible
        if eligible:
            target = eligible[0]
            card = await call(
                "relationship_interact",
                revision=card["revision"],
                target_id=target,
                action="appreciate",
                evidence=None,
            )
            card = await journey(card, target, "invite_date")
            status = await call("relationship_journey_status")
            assert status["history"][0]["participant_id"] == first
        for _ in range(12):
            print("saving", card["year"], card["stage"])
            card = await call(
                "play_planned_year", revision=card["revision"], plan_id="financial_focus"
            )
            available = (await call("life_action_catalog"))["kinds"][0]["availability"]
            catalog = available["contracts"]
            comparison = available["studio_comparison"]
            combined = comparison["estimates"][1]
            assert combined["steps"] == ["buy_title", "move_home"]
            assert combined["cost_cents"] == 3_040_000
            assert combined["cash_gap_cents"] == max(0, 3_040_000 - comparison["cash_cents"])
            town = catalog["rules"]["buy_title"]["subjects"][0]["id"]
            args = dict(
                kind="everyday",
                parameters=dict(
                    actions=[step("buy_title", town, 90), step("move_home", town, 120)],
                    budget_cents=3040000,
                ),
            )
            q = await client.call_tool("preview_life_action", args)
            assert q.isError == (combined["cash_gap_cents"] > 0)
            if q.isError:
                assert "available savings" in str(q.content)
                print("blocked", str(q.content)[:240])
                continue
            card = await call(
                "life_action_decide",
                revision=card["revision"],
                offer_digest=q.structuredContent["offer_digest"],
                **args,
            )
            ledger = (await call("life_action_catalog"))["kinds"][0]["availability"]["contracts"]
            assert ledger["occupied_studio"] == town and town in ledger["titles_by_location_event"]
            print("home", card["revision"], card["year"], town, ledger["titles_by_location_event"])
            return
        pytest.fail("Campaign did not reach title acquisition")


def test_certificate_changes_qualified_employer_decision_without_waiving_prerequisites():
    w = fixture(seed=3)
    control = w.model_copy(deep=True)
    execute(w, [step("course", "kitchen", 480)], 2500)
    with pytest.raises(ValueError, match="cooking"):
        a.preview(w, [step("apply_job", "chef")], 0)
    for life in (w, control):
        life.protagonist().skills["cooking"] = 4.
    control.protagonist().career.human_capital = w.protagonist().career.human_capital
    application = [step("apply_job", "chef")]
    assert a.preview(control, application, 0)["outcomes"][0]["impacts"]["accepted"] == 0
    offer, _ = execute(w, [*application, step("project", "delivery")])
    assert offer["outcomes"][0]["impacts"]["accepted"] == 1
    assert offer["outcomes"][1]["occupation"] == w.protagonist().career.current_occupation.title
    with pytest.raises(ValueError, match="license"):
        a.preview(w,[step("apply_job","doctor")],0)


def test_calendar_trip_boundary_and_duplicate_title_rollback():
    w = pair()
    w.locations["port"] = Location(id="port", name="Port")
    w.protagonist().finances.post("liquid_savings",credit=6_000_000)
    title = step("buy_title","port",90)
    before = w.model_dump_json()
    with pytest.raises(ValueError, match="Duplicate title"):
        a.preview(w,[title,title],6_000_000)
    assert before == w.model_dump_json()
    execute(w,[dict(title,day=364)],3_000_000)
    q = trips.preview(w,"n",2,"domestic","date",1_000_000)
    assert q["reason"]=="annual_duration_exhausted" and q["alternative_days"]==[1]
    assert travel(w,days=1,scope="domestic")[0]["response"]=="accept"
    assert a.status(w)["contracts"]["day_used_through"]==365
    with pytest.raises(ValueError, match="remaining activity day"):
        a.preview(w,[step("rest")],0)
