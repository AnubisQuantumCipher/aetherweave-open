"""Run a real MCP restart, handoff, competing-client retry, and callback."""

import argparse
import asyncio
import json
from contextlib import asynccontextmanager
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from continuity import SessionStore, resolve_favor
from decisions import contact_read


def refuse_bad_callback(state, sibling):
    before = state.payloads()
    assert "npc_offer" not in contact_read(state, sibling, "")
    try:
        resolve_favor(state.world, state.favor, "accept")
    except ValueError as exc:
        assert "not available" in str(exc)
    else:
        raise AssertionError("Invalid callback allowed a transfer")
    assert state.payloads() == before


@asynccontextmanager
async def client(path, *, read_only=False):
    script = Path(__file__).with_name("server.py")
    env = dict(os.environ, AETHERWEAVE_ALPHA_DB=str(path))
    if read_only:
        env["AETHERWEAVE_MCP_READ_ONLY"] = "1"
    async with stdio_client(StdioServerParameters(command=sys.executable, args=[str(script)], env=env)) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()

            async def call(name, error=False, **args):
                answer = await s.call_tool(name, args)
                assert bool(answer.isError) == error, (name, answer)
                return answer.structuredContent
            yield call


async def review_only(path):
    async with client(path) as play:
        before = await play("start_life", seed=3)
        assert before["next_year"]["commit_tool"] == "play_planned_year"
    async with client(path, read_only=True) as review:
        for tool in ("show_life_card", "open_dashboard", "recap_life"):
            guide = (await review(tool))["next_year"]
            assert "commit_tool" not in guide and guide["all_plans_tool"] == "year_plan"
            assert "same local save" in guide["instruction"]
        voice = await review("voice_plan")
        assert "Read-only local" in voice["commit_instruction"]
        routes = (await review("life_action_catalog"))["existing_routes"]
        assert routes and all(r["preview"] and "commit" not in r for r in routes)
        contact = (await review("relationship_contacts"))["contacts"][0]
        view = await review("inspect_contact", target_id=contact["id"])
        assert "Read-only local" in view["commit_instruction"]
        await review("play_planned_year", error=True, revision=1, plan_id=voice["choices"][0]["id"])
    async with client(path) as play:
        assert before == await play("show_life_card")
    print("PASS local read-only onboarding and unchanged writable card")


async def main(path, *, stop_at_offer=False):
    async with client(path) as a:
        # Seed 5 has multiple legitimate heirs after the kinship/economy corrections.
        state = await a("start_life", seed=5)
        while state["stage"] != "ended" and state["revision"] < 105:
            state = await a("play_one_year", revision=state["revision"], choice_id="family")
        assert state["heirs"], state
        state = await a("continue_as_heir", revision=state["revision"], heir_id=state["heirs"][0]["id"])
        assert state["stage"] == "legacy"
    # The first process is closed. A fresh transport must see the exact state.
    async with client(path) as b, client(path) as c:
        assert state == await b("show_life_card") == await c("show_life_card")
        assert (await b("recap_life"))["revision"] == state["revision"]
        attempts = await asyncio.gather(
            b("choose_legacy", revision=state["revision"], choice_id="share"),
            c("choose_legacy", revision=state["revision"], choice_id="share"),
            return_exceptions=True,
        )
        assert sum(isinstance(a, dict) for a in attempts) == 1, attempts
        state = await b("show_life_card")
        store = SessionStore(str(path))
        with store.session() as disk:
            assert disk.favor is not None
            original_year = disk.world.event_log[disk.favor.cause].year
        for _ in range(8):
            if state["stage"] != "playing":
                break
            state = await c("play_one_year", revision=state["revision"], choice_id="family")
        assert state["stage"] == "favor", state
        assert state["year"] >= original_year + 3
        recap = await b("recap_life")
        assert recap["offer"] == state["favor"]
        history = await b("read_life_history", year=state["year"], person=state["favor"]["sibling"])
        assert history["time_resolution"] == "year"
        assert history["revision"] == state["revision"]
        assert any(e["title"] == "A sibling remembers" and e["cause"]["year"] == original_year
                   for e in history["events"])
        assert not (await b("read_life_history", person="No Such Fictional Person"))["events"]
        assert recap["reason"] == state["favor"]["reason"]
        assert recap["reason"]["year"] == original_year
        assert "from the inheritance" in recap["reason"]["description"]
        # Validate the newly committed annual receipt against the actual
        # persisted journal; compare every canonical card field on re-read.
        summary = state["year_summary"]
        assert summary["revision"] == state["revision"] and summary["to_year"] == state["year"]
        assert summary["from_year"] + 1 == summary["to_year"]
        assert len(summary["events"]) == min(summary["event_count"], 12)
        with store.session() as disk:
            assert disk.revision == state["revision"]
            assert disk.world.protagonist_id == summary["protagonist_id"]
            m = summary["finances"]["movements_v1"]
            assert (m["actor_id"], m["revision"], m["year"]) == (
                disk.world.protagonist_id, disk.revision, disk.world.current_year-1)
            assert m["income_close_cents"] == disk.world.protagonist().finances.cents("annual_income")
            assert len(m["entries"]) <= 32
            assert "movements_v1" not in disk.payloads()[0]
            for receipt in summary["events"]:
                entry = disk.world.event_log[receipt["event_index"]]
                assert (entry.year, entry.title[:120], entry.origin[:120], entry.description[:240]) == (
                    receipt["event_year"], receipt["title"], receipt["origin"], receipt["description"])
        state = {key: value for key, value in state.items() if key != "year_summary"}
        assert await b("show_life_card") == state
        await c("play_one_year", error=True, revision=state["revision"], choice_id="drift")
        assert await b("show_life_card") == state
    if stop_at_offer:
        async with client(path) as demo:
            assert await demo("show_life_card") == state
            print(json.dumps({"fictional_scene": await demo("recap_life"), "offer": state["favor"]}))
        return
    async with client(path) as switch:
        revision = state["revision"]
        fresh = await switch("new_life", revision=revision)
        assert fresh["favor"] is None and fresh["legacy"] is None
        restored = await switch("resume_life", revision=revision + 1, slot=revision)
        assert restored == dict(state, revision=revision + 2, paused=restored["paused"])
        assert await switch("read_life_history", year=state["year"], person=state["favor"]["sibling"]) == dict(history, revision=revision + 2)
        state = restored
    # Restart again while the offer is open; accept advances no time.
    async with client(path) as d:
        assert await d("show_life_card") == state
        with store.session() as disk:
            h, s = disk.favor.heir_id, disk.favor.sibling_id
            amount = disk.favor.cents / 100
            before = [disk.world.characters[k].finances.liquid_savings for k in (h,s)]
        scene = await d("relationship_scene", target_id=s)
        brief = await d("inspect_contact", target_id=s)
        assert scene["npc_offer"] == brief["npc_offer"]
        offered = scene["npc_offer"]
        assert offered["cause_index"] == state["favor"]["reason"]["event_index"]
        assert offered["cents"] == state["favor"]["cents"]
        assert offered["choices"] == state["favor"]["choices"]
        assert offered["revision"] == state["revision"]
        assert not scene["choices"] and not scene["outing_options"]["modes"]
        assert not brief["next_step"] and scene["read_only"] and brief["read_only"]
        assert "npc_offer" not in await d("inspect_contact", target_id=s, topic="invented deal")
        assert await d("show_life_card") == state
        with store.session() as disk:
            event = disk.world.event_log[offered["event_index"]]
            assert event.involved == [s, h] and event.origin == "rule:family_callback"
            assert event.cause_id == offered["cause_index"]
            assert "npc_offer" not in contact_read(disk, s, "", brief=True, memory_year=state["year"])
            altered = disk.model_copy(deep=True)
            altered.world.event_log[offered["event_index"]].cause_id = None
            refuse_bad_callback(altered, s)
            forged = event.model_copy(update={"description": "A commitment that was never made."})
            altered.world.event_log[offered["event_index"]] = forged
            refuse_bad_callback(altered, s)
            altered.world.event_log[offered["event_index"]] = event
            altered.world.event_log.append(event)
            refuse_bad_callback(altered, s)
            assert before == [disk.world.characters[k].finances.liquid_savings for k in (h,s)]
        result = await d("answer_family_offer", revision=state["revision"], choice_id="accept")
        assert "npc_offer" not in await d("relationship_scene", target_id=s)
        assert result["stage"] == "playing" and result["year"] == state["year"]
        await d("answer_family_offer", error=True, revision=state["revision"], choice_id="accept")
        with store.session() as disk:
            after = [disk.world.characters[k].finances.liquid_savings for k in (h,s)]
            assert abs(after[0]-before[0]-amount) < 0.00001
            assert abs(after[1]-before[1]+amount) < 0.00001
            assert disk.world.event_log[-1].cause_id == state["favor"]["reason"]["event_index"]
        follow = await d("play_one_year", revision=result["revision"], choice_id="family")
        assert follow["year"] == result["year"] + 1
        print(f"PASS: MCP restarts and offer restoration, same save on two clients, one gift despite retries; "
              f"{state['name']}'s sibling gave a traceable offer in {state['year']} for an act "
              f"in {original_year}. Accept did not advance time; next turn advanced one year.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo-db", type=Path, help="New private save for the seeded demo scene")
    args = parser.parse_args()
    if args.demo_db:
        if args.demo_db.exists():
            parser.error("Refusing to overwrite an existing demo save.")
        asyncio.run(main(args.demo_db, stop_at_offer=True))
    else:
        with TemporaryDirectory() as folder:
            asyncio.run(review_only(Path(folder) / "review.sqlite"))
            asyncio.run(main(Path(folder) / "fictional-life.sqlite"))
