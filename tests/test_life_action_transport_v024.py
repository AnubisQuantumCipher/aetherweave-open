"""Real stdio player action path and strict extra argument regression."""
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_real_stdio_composable_intents_and_exact_arguments(tmp_path):
    env = {**os.environ, "HOME": str(tmp_path), "XDG_DATA_HOME": str(tmp_path),
           "PYTHONPATH": str(ROOT / "src")}
    for k in ("AETHERWEAVE_ALPHA_DB", "AETHERWEAVE_MCP_READ_ONLY", "AETHERWEAVE_MCP_LEGACY_CARD"):
        env.pop(k, None)
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "integrations/chatgpt/server.py")],
                                  cwd=tmp_path, env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        async def call(name, **args):
            r = await client.call_tool(name,args)
            assert not r.isError, r
            return r.structuredContent
        await call("start_life",seed=513)
        before=await call("show_life_card")
        catalog=await call("life_action_catalog")
        assert {k["kind"] for k in catalog["kinds"]} == {"journey","proposal","everyday"}
        assert before==await call("show_life_card")
        parameters={"actions":[{"kind":"rest","subject":"","minutes":60,"amount_cents":0},
                               {"kind":"exercise","subject":"","minutes":45,"amount_cents":0}],
                    "budget_cents":0}
        preview=await call("preview_life_action",kind="everyday",parameters=parameters)
        assert preview["minutes"]==105 and preview["quoted_cents"]==0
        assert before==await call("show_life_card")
        args=dict(revision=before["revision"],kind="everyday",parameters=parameters,
                  offer_digest=preview["offer_digest"])
        assert (await client.call_tool("life_action_decide",{**args,"extra":True})).isError
        assert (await client.call_tool("preview_life_action",{"kind":"everyday","parameters":parameters,"duration_days":30})).isError
        assert (await client.call_tool("life_action_decide",{**args,"offer_digest":"0"*64})).isError
        assert before==await call("show_life_card")
        result=await call("life_action_decide",**args)
        assert result["revision"]==before["revision"]+1 and result["year"]==before["year"]
        assert result["life_action_receipt"]["impacts"]["spent_cents"]==0
        assert (await client.call_tool("life_action_decide",args)).isError
        assert (await call("show_life_card"))["revision"]==result["revision"]
        contacts=(await call("relationship_contacts"))["contacts"]
        target=contacts[0]["id"]
        # Sol's material-term bug: never silently ignore money or duration fields.
        assert (await client.call_tool("relationship_interact",{"revision":result["revision"],"target_id":target,
            "action":"gift_support","amount_cents":2000})).isError
        assert (await client.call_tool("preview_living_moment",{"target_id":target,"activities":["walk"],"mode":"social","budget_cents":0,
            "duration_days":30})).isError
        assert (await call("show_life_card"))["revision"]==result["revision"]

        stale = await client.call_tool("play_planned_year", {"revision": 1, "plan_id": "health_focus"})
        assert stale.isError and "REVISION_CONFLICT" in stale.content[0].text
        assert "Offered revision 1, saved revision 2" in stale.content[0].text
        assert (await call("show_life_card"))["revision"] == 2
        fresh = await call("year_plan")
        assert any(c["id"] == "health_focus" for c in fresh["choices"])
        annual = await call("play_planned_year", revision=fresh["revision"], plan_id="health_focus")
        assert annual["year_summary"]["revision"] == annual["revision"] == 3
        assert annual["year"] == before["year"] + 1
