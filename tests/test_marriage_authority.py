"""Regression for marriage as one world fact, including genuine stdio commits."""

import json
import os
import random
import sqlite3
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from aetherweave.agents import family, npc_background_agent as npc, travel_agent
from aetherweave.agents.legacy import _marriage_years
from aetherweave.agents.narrative_weaver import NarrativeWeaver
from aetherweave.models import Character, Event, WorldState
from aetherweave.models.location import Location
from aetherweave.models.relationships import Relationship
from aetherweave.simulation import (
    everyday_agency as a,
    relationship_journey as j,
    shared_journeys as t,
)
from aetherweave.simulation import living_relationships as social, personal_contracts as c
from aetherweave.simulation.engine import default_director, continue_as_child
from aetherweave.simulation.life_journal import chronicle
from aetherweave.simulation.action_classifier import _set_location
from test_everyday_agency_v024 import step, execute
from test_shared_journeys_v024 import fixture as pair, travel

ROOT = Path(__file__).resolve().parents[1]


def engaged():
    w = pair()
    w.current_year += 1
    social.interact(w, "n", "appreciate")
    j.decide(
        w, "n", "commit_relationship", j.preview(w, "n", "commit_relationship")["offer_digest"]
    )
    assert travel(w)[0]["response"] == "accept"
    t.decide_proposal(w, "n", t.preview_proposal(w, "n")["offer_digest"])
    w.characters["n"].health.stress_load = 0.2
    return w


def plan():
    return [
        step("buy_title", "port", 90),
        step("move_home", "port", 120),
        step("wedding", "n"),
        step("share_home", "n"),
    ]


def ready():
    w = engaged()
    w.locations["port"] = Location(id="port", name="Port")
    w.protagonist().finances.post("liquid_savings", credit=4_000_000)
    w.characters["n"].values_alignment["freedom"] = 0.5
    for person in w.characters.values():
        person.finances.canonicalize()
        person.career.canonicalize_wage()
    return w


def household():
    w = ready()
    execute(w, plan(), 3_040_000)
    return w


def check(w):
    assert "Married to Companion" in NarrativeWeaver.canonical_summary(w)
    assert "not marriage" not in NarrativeWeaver.canonical_summary(w)
    assert family._current_partner_id(w) == "n"
    for actor, partner in (("p", "n"), ("n", "p")):
        assert family.known_union_partners(w, actor) == {partner}
        assert c.spouse_id(w, actor) == partner
        for mod in (family, npc, travel_agent):
            assert mod._is_married(w.characters[actor], w)
        assert "marriage_year" not in w.characters[actor].values_alignment
    assert a.status(w)["contracts"]["spouse_id"] == "n"
    assert j.status(w)["stage"] == "married"
    assert t.status(w)["spouse_id"] == "n"
    tree = social.family_snapshot(w)
    assert tree["household"]["spouse_id"] == "n"
    assert not tree["edges"]
    marriages = [
        x
        for x in social.world_updates(w)["events"]
        if x["kind"] == "marriage" and {"p", "n"}.intersection(x["participant_ids"])
    ]
    assert [x["participant_ids"] for x in marriages] == [["p", "n"]]
    view = chronicle(w, 12, "threads")["relationship_journey"]
    assert view["status"] == "married" and w.event_log[view["event_index"]].impacts["accepted"] == 1


def test_reported_zero_budget_wedding_and_declined_controls():
    w = engaged()
    assert c.spouse_id(w, "p") is None
    decline = w.model_copy(deep=True)
    decline.characters["n"].health.stress_load = 0.8
    execute(decline, [step("wedding", "n")])
    assert not c.married(decline, decline.relationship_journey)
    assert not any(e["kind"] == "marriage" for e in social.world_updates(decline)["events"])
    execute(w, [step("wedding", "n")])
    check(w)
    assert c.household(w, "p")["housemate_id"] is None
    assert a.status(w)["contracts"]["family_planning"]["supported"]
    assert not a.status(w)["contracts"]["family_planning"]["records"]
    assert family.FamilyAgent()._maybe_child(w, w.current_year, random.Random(1)) is None
    assert (
        npc.NpcBackgroundAgent()._maybe_npc_child(
            w, w.characters["n"], w.current_year, random.Random(1)
        )
        is None
    )
    with pytest.raises(ValueError):
        a.preview(w, [step("wedding", "n")], 0)


def test_annual_restart_household_and_divorce(monkeypatch):
    w = household()
    monkeypatch.setattr(npc, "_NPC_MARRIAGE_ANNUAL_PROB", 1.0)
    old = w.model_copy(deep=True)
    for _ in range(3):
        default_director(w).run_year()
        w = WorldState.model_validate_json(w.model_dump_json())
        check(w)
        assert c.household(w, "p")["housemate_id"] == "n"
        assert not family._children_of(w, "p")
        assert w.event_log[: len(old.event_log)] == old.event_log
    assert _marriage_years(w, w.protagonist()) == 3
    with pytest.raises(ValueError):
        _set_location("other")(w)
    forged = w.model_copy(deep=True)
    forged.characters["n"].location_id = "elsewhere"
    with pytest.raises(ValueError, match="household"):
        a.validate_committed_world(forged)
    q = j.preview(w, "n", "withdraw")
    assert q["divorce"]
    j.decide(w, "n", "withdraw", q["offer_digest"])
    assert j.status(w)["stage"] == "divorced"
    assert "Divorced" in NarrativeWeaver.canonical_summary(w)
    assert c.household(w, "p")["housemate_id"] is None
    assert family.known_union_partners(w, "p") == set()
    w.current_year += 2
    assert _marriage_years(w, w.protagonist()) == 3
    assert "port" in c.household(w, "p")["titles_by_location_event"]


@pytest.mark.parametrize("who", ["p", "n"])
def test_loss_and_heir_without_inherited_consent_or_deed(who):
    w = household()
    w.current_year += 2
    w.characters[who].death_year = w.current_year
    w.event_log.append(
        Event(
            year=w.current_year,
            category="health",
            origin="rule:engine",
            title="Death",
            description="Died",
            tags=["death"],
            involved=[who],
        )
    )
    assert c.spouse_id(w, "p") is None
    j.close_invalid(w, cause_id=len(w.event_log) - 1)
    assert _marriage_years(w, w.protagonist()) == 2
    assert c.household(w, "p")["housemate_id"] is None
    a.validate_committed_world(w)
    if who == "n":
        assert j.status(w)["stage"] == "widowed"
        assert "Widowed" in NarrativeWeaver.canonical_summary(w)
        return
    # A pre-existing child is a test precondition, never inferred from consent.
    w.characters["kid"] = Character(id="kid", name="Heir", birth_year=1996)
    w.graph.upsert(
        Relationship(from_id="p", to_id="kid", history=[{"kind": "parent_child", "year": 1996}])
    )
    before = w.model_copy(deep=True)
    keys = ("liquid_savings", "real_estate_value", "depreciating_assets")

    def total(world):
        return sum(world.characters[x].finances.cents(k) for x in ("p", "kid") for k in keys)

    continue_as_child(w, "kid")
    w = WorldState.model_validate_json(w.model_dump_json())
    assert total(w) == total(before)
    assert w.event_log == before.event_log
    assert not c.household(w, "kid")["titles_by_location_event"]
    assert c.spouse_id(w, "kid") is None and _marriage_years(w, w.protagonist()) == 0
    assert not family.known_union_partners(w, "kid")
    a.validate_committed_world(w)
    t.validate_committed_world(w)


def test_npc_ending_and_unrelated_receipt():
    w = household()
    w.current_year += 1
    w.graph.get("n", "p").trust = 5.0
    assert j.close_invalid(w) is None
    w.event_log.append(
        Event(
            year=w.current_year,
            category="social",
            title="Broken",
            description="Promise broken",
            involved=["p", "n"],
            actor_id="p",
            tags=["living_relationship", "broken"],
            origin="rule:living_relationships",
        )
    )
    j.close_invalid(w)
    assert j.status(w)["stage"] == "divorced" and c.spouse_id(w, "n") is None
    assert c.household(w, "p")["housemate_id"] is None
    a.validate_committed_world(w)


@pytest.mark.asyncio
async def test_stdio_ceremony_annual_reopen_and_divorce(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "integrations/chatgpt"))
    from continuity import SessionStore, Session
    from decisions import validate_lives

    db = tmp_path / "fixture.sqlite"
    store = SessionStore(str(db))
    state = Session(world=ready(), revision=12)
    validate_lives(state)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE aetherweave_alpha_v1 SET data=? WHERE id=1", (state.model_dump_json(),)
        )
    env = {
        **os.environ,
        "HOME": str(tmp_path),
        "XDG_DATA_HOME": str(tmp_path),
        "PYTHONPATH": str(ROOT / "src"),
        "AETHERWEAVE_ALPHA_DB": str(db),
    }
    for key in ("AETHERWEAVE_MCP_READ_ONLY", "AETHERWEAVE_MCP_LEGACY_CARD"):
        env.pop(key, None)
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "integrations/chatgpt/server.py")],
        cwd=tmp_path,
        env=env,
    )
    for restart in [False, True]:
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()

            async def call(name, **args):
                r = await client.call_tool(name, args)
                assert not r.isError, str(r.content)[:600]
                return r.structuredContent

            if not restart:
                args = dict(kind="everyday", parameters=dict(actions=plan(), budget_cents=3040000))
                q = await call("preview_life_action", **args)
                assert q["outcomes"][2]["response"] == "accept"
                assert (await call("show_life_card"))["revision"] == 12
                card = await call(
                    "life_action_decide", revision=12, offer_digest=q["offer_digest"], **args
                )
                assert card["relationship_journey"]["stage"] == "married"
                assert card["household"]["housemate_id"] == "n"
                card = await call("play_one_year", revision=13, choice_id="drift")
                assert card["revision"] == 14
                continue
            assert (await call("show_life_card"))["relationship_journey"]["stage"] == "married"
            assert (await call("family_tree"))["household"]["spouse_id"] == "n"
            assert (await call("chronicle_summary", view="threads"))["relationship_journey"][
                "status"
            ] == "married"
            with store.session() as saved:
                check(saved.world)
            end = dict(target_id="n", step="withdraw")
            q = await call("preview_relationship_journey", **end)
            assert q["divorce"]
            card = await call(
                "relationship_journey_decide", revision=14, offer_digest=q["offer_digest"], **end
            )
            assert card["relationship_journey"]["stage"] == "divorced"
            assert card["household"]["spouse_id"] is None
            assert (
                await client.call_tool(
                    "relationship_journey_decide",
                    dict(revision=14, offer_digest=q["offer_digest"], **end),
                )
            ).isError


def test_one_marriage_milestone_no_duplicate_ceremony():
    from aetherweave.agents.wedding_agent import WeddingAgent
    from aetherweave.agents.memory import _build_memory
    from aetherweave.agents.emotion_agent import EmotionAgent
    from aetherweave.agents.consequence import ConsequenceAgent
    from aetherweave.exporters.tombstone import _key_moments

    w = household()
    raw = w.model_dump_json()
    wedding = w.event_log[c.union_record(w, w.relationship_journey)["marriage_event"]]
    assert _build_memory(wedding, w.current_year).tags[-1] == "marriage"
    assert EmotionAgent._impacts_for(wedding)["joy"] == 0.40
    assert ConsequenceAgent._infer_valence(wedding) == 0.65
    assert _key_moments(w).count({"title": "Marriage", "year": w.current_year}) == 1
    assert WeddingAgent().tick(w, w.current_year, lambda _: random.Random(1)) == []
    assert c.household(w, "n")["housemate_id"] == "p"
    assert c.household(w, "n")["titles_by_location_event"] == {}
    assert social.scene(w, "n")["union"]["status"] == "married"
    assert w.model_dump_json() == raw


def test_counterfeit_wedding_and_post_closure_household_rejected():
    w = household()
    receipt = c.union_record(w, w.relationship_journey)
    forged = w.model_copy(deep=True)
    forged.event_log[receipt["marriage_event"]].involved = ["n", "p"]
    with pytest.raises(ValueError):
        a.validate_committed_world(forged)
    forged = w.model_copy(deep=True)
    forged.characters["n"].values_alignment["marriage_year"] = float(w.current_year)
    with pytest.raises(ValueError):
        j.validate_world(forged)
    j.decide(w, "n", "withdraw", j.preview(w, "n", "withdraw")["offer_digest"])
    assert any(x["kind"] == "divorce" for x in social.world_updates(w)["events"])
    raw = w.model_dump_json()
    with pytest.raises(ValueError):
        a.preview(w, [step("share_home", "n")], 0)
    assert raw == w.model_dump_json()
