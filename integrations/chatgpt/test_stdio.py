"""End-to-end checks over the real MCP stdio transport."""

import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def smoke() -> None:
    script = Path(__file__).with_name("server.py")
    async with stdio_client(
        StdioServerParameters(command=sys.executable, args=[str(script)], env=dict(os.environ))
    ) as (receive, send):
        async with ClientSession(receive, send) as session:
            await session.initialize()

            async def call(name: str, **args):
                result = await session.call_tool(name, args)
                assert not result.isError, result
                assert result.structuredContent is not None, result
                return result.structuredContent

            tools = {tool.name: tool for tool in (await session.list_tools()).tools}
            assert set(tools) == {"show_life_card", "open_dashboard", "chronicle_summary", "render_chronicle", "start_life", "play_one_year", "continue_as_heir", "choose_legacy",
                                  "new_life", "resume_life", "recap_life", "answer_family_offer", "read_life_history", "relationship_contacts", "relationship_scene", "relationship_interact", "family_tree", "world_updates", "year_plan", "play_planned_year", "voice_plan", "inspect_contact", "life_recap", "life_journal", "shared_ambition_status", "preview_shared_ambition", "shared_ambition_propose", "shared_ambition_decide", "relationship_journey_status", "preview_relationship_journey", "relationship_journey_decide", "npc_agency_status", "npc_agency_enable", "recorded_event_evidence", "living_moment_status", "preview_living_moment", "living_moment_decide","life_action_catalog","travel_preferences","preview_life_action","life_action_decide"}
            assert not tools["show_life_card"].meta
            assert not tools["chronicle_summary"].meta
            uri = tools["open_dashboard"].meta["ui"]["resourceUri"]
            content = (await session.read_resource(uri)).contents[0]
            assert content.mimeType == "text/html;profile=mcp-app"
            assert "One life. A world that goes on." in content.text
            assert (await call("show_life_card"))["stage"] == "start"
            cr = (await session.read_resource(tools["render_chronicle"].meta["ui"]["resourceUri"])).contents[0]
            assert "The Living Chronicle" in cr.text
            assert (await call("chronicle_summary"))["stage"] == "start"
            # Seed 100 no longer guarantees heirs after correcting kinship and economics. Seed 5 is a genuine heir path.
            state = await call("start_life", seed=5)
            assert (await call("start_life", seed=999)) == state
            original = state
            for view in ("life", "family", "threads", "finances"):
                a = await call("chronicle_summary", view=view)
                b = await call("render_chronicle", view=view)
                assert a == b and a["revision"] == state["revision"] and a["read_only"]
            assert await call("show_life_card") == state
            guided = await call("year_plan")
            assert guided["guide"]["phase"] == "first_year"
            assert 1 <= len(guided["guide"]["recommended_choice_ids"]) <= 3
            assert set(guided["guide"]["recommended_choice_ids"]) <= {c["id"] for c in guided["choices"]}
            voice = await call("voice_plan")
            assert voice["revision"] == state["revision"] and voice["read_only"]
            assert [c["id"] for c in voice["choices"]] == guided["guide"]["recommended_choice_ids"]
            assert (await call("voice_plan", plan_id=voice["choices"][0]["id"]))["selected"]["id"] == voice["choices"][0]["id"]
            compound = await call("voice_plan", objective="home_savings", constraint="protect_stress")
            assert compound["constraint_guaranteed"] is False
            assert compound["blocker"] and any(c["id"] == "restore_balance" for c in compound["choices"])
            assert await call("show_life_card") == state
            assert (await call("life_recap", opt_in=False))["status"] == "opt_in_required"
            assert (await call("life_recap", opt_in=True))["revision"] == state["revision"]
            assert (await call("life_journal", limit=1))["format"] == "aetherweave-life-journal-v1"
            contact = (await call("relationship_contacts"))["contacts"][0]
            assert (await call("inspect_contact", target_id=contact["id"]))["read_only"]
            assert tools["play_planned_year"].annotations.destructiveHint is True
            assert await call("show_life_card") == state
            bad = await session.call_tool("play_one_year", {
                "revision": state["revision"], "choice_id": "invent-child",
            })
            assert bad.isError and await call("show_life_card") == state
            assert "year_plan" in bad.content[0].text
            unknown = await session.call_tool("unsupported_sentinel", {})
            assert unknown.isError and "unsupported_sentinel" not in unknown.content[0].text
            assert "life_action_catalog" in unknown.content[0].text and "year_plan" in unknown.content[0].text
            assert await call("show_life_card") == state
            assert state["choices"] == [] and state["next_year"]["shortlist_tool"] == "voice_plan"
            state = await call("play_one_year", revision=state["revision"], choice_id="social")
            assert state["year"] == original["year"] + 1
            assert "Social decision" in state["story"] or "spend time with friends and family" in state["story"]
            # A successful decision includes a transient, evidence-linked
            # receipt; the read-only card projects only the committed state.
            summary = state["year_summary"]
            assert summary["revision"] == state["revision"] == original["revision"] + 1
            assert summary["from_year"] == original["year"]
            assert summary["to_year"] == state["year"]
            assert len(summary["events"]) == min(summary["event_count"], 12)
            assert summary["event_count"] > 0
            for event in summary["events"]:
                evidence = await call("recorded_event_evidence",
                    revision=state["revision"], protagonist_id=summary["protagonist_id"],
                    event_index=event["event_index"], event_year=event["event_year"],
                    expected_title=event["title"])
                assert evidence["status"] == "recorded_fields_match" and evidence["read_only"]
                assert evidence["event"]["origin"] == event["origin"]
                assert evidence["event"]["description"][:240] == event["description"]
            canonical = {k: v for k, v in state.items() if k != "year_summary"}
            assert await call("show_life_card") == canonical
            retry = await session.call_tool("play_one_year", {
                "revision": original["revision"], "choice_id": "social",
            })
            assert retry.isError and await call("show_life_card") == canonical
            years = 1
            for _ in range(105):
                if state["stage"] == "ended":
                    break
                state = await call("play_one_year", revision=state["revision"], choice_id="family")
                years += 1
            assert state["stage"] == "ended" and state["heirs"], state
            heir = state["heirs"][0]
            successor = await call("continue_as_heir", revision=state["revision"], heir_id=heir["id"])
            assert successor["name"] == heir["name"] and successor["year"] == state["year"]
            assert successor["stage"] == "legacy"
            assert successor["legacy"]["parent_name"] == state["name"]
            assert successor["legacy"]["inherited_cents"] > 0
            assert {c["id"] for c in successor["legacy"]["choices"]} == {"keep", "share"}
            assert (await call("show_life_card")) == successor
            blocked = await call("year_plan")
            assert blocked["choices"] == blocked["guide"]["recommended_choice_ids"] == []
            assert blocked["guide"]["all_choices_available"] is False
            contacts = await call("relationship_contacts")
            assert contacts["contacts"]
            scene = await call("relationship_scene", target_id=contacts["contacts"][0]["id"])
            assert scene["choices"] == []
            assert await call("show_life_card") == successor
            premature = await session.call_tool("play_one_year", {
                "revision": successor["revision"], "choice_id": "drift",
            })
            assert premature.isError and await call("show_life_card") == successor
            resolved = await call("choose_legacy", revision=successor["revision"], choice_id="share")
            assert resolved["stage"] == "playing" and resolved["year"] == successor["year"]
            assert "Their trust in you rose" in resolved["story"]
            repeat = await session.call_tool("choose_legacy", {
                "revision": successor["revision"], "choice_id": "share",
            })
            assert repeat.isError and await call("show_life_card") == resolved
            following = await call("play_one_year", revision=resolved["revision"], choice_id="family")
            assert following["year"] == resolved["year"] + 1
            next_plan = await call("year_plan")
            plan_id = next_plan["guide"]["recommended_choice_ids"][0]
            committed = await call("play_planned_year", revision=following["revision"], plan_id=plan_id)
            assert committed["year"] == following["year"] + 1
            back = await call("year_plan")
            assert back["guide"]["phase"] == "returning"
            assert back["guide"]["recent_evidence"] == committed["plan_receipt"]["path_evidence"]
            tracked = await call("voice_plan", objective="career", constraint="protect_stress")
            assert tracked["last_outcome"] == committed["plan_receipt"]["path_evidence"]
            assert (await call("show_life_card"))["revision"] == committed["revision"]
            print(f"PASS: 41 MCP tools, {years} years, handoff to {heir['name']}, "
                  "share decision and rejected duplicate; heir continued another year.")
            assert tools["preview_living_moment"].annotations.readOnlyHint is True
            assert tools["living_moment_decide"].annotations.destructiveHint is True
            c=await call("new_life",revision=committed["revision"],seed=1)
            for _ in range(13):
                c=await call("play_one_year",revision=c["revision"],choice_id="drift")
            n="peer_2008_0"
            c=await call("relationship_interact",revision=c["revision"],target_id=n,action="appreciate",evidence=None)
            invitation=await call("preview_relationship_journey",target_id=n,step="invite_date")
            c=await call("relationship_journey_decide",revision=c["revision"],target_id=n,step="invite_date",offer_digest=invitation["offer_digest"])
            c=await call("play_planned_year",revision=c["revision"],plan_id="financial_focus")
            a=dict(target_id=n,activities=["gym","healthy_dinner","movie"],mode="date",budget_cents=10000)
            c=await call("show_life_card")  # Capture canonical card, not transient plan receipt.
            offer=await call("preview_living_moment",**a)
            assert offer["response"]=="accept" and offer["quoted_cents"]==8900
            assert await call("show_life_card")==c
            done=await call("living_moment_decide",revision=c["revision"],**a,offer_digest=offer["offer_digest"])
            assert done["year"]==c["year"] and done["revision"]==c["revision"]+1
            assert done["moment_receipt"]["impacts"]["spent_cents"]==8900
            status=await call("living_moment_status");assert status["recent"][-1]["activities"]==a["activities"]
            stale=await session.call_tool("living_moment_decide",dict(revision=c["revision"],**a,offer_digest=offer["offer_digest"]))
            assert stale.isError and (await call("show_life_card"))["revision"]==done["revision"]
            print("PASS real stdio ordered moment with independent response, exact cost, memory and stale refusal.")



if __name__ == "__main__":
    asyncio.run(smoke())
