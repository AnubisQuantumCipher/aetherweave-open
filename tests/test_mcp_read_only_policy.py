"""Actual stdio admission: arbitrary JSON RPC caller cannot write in strict mode."""
from pathlib import Path
import os
import sys
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT=Path(__file__).resolve().parents[1]

@pytest.mark.asyncio
@pytest.mark.parametrize("alpha", [False,True])
async def test_strict_stdio_refuses_writes_before_save(tmp_path,alpha):
    args=[str(ROOT/'integrations/chatgpt/server.py')] if alpha else ["-m","aetherweave.mcp_server"]
    env={**os.environ,"HOME":str(tmp_path),"XDG_DATA_HOME":str(tmp_path),
         "AETHERWEAVE_MCP_READ_ONLY":"1","PYTHONPATH":str(ROOT/'src')}
    env.pop("AETHERWEAVE_ALPHA_DB",None)
    params=StdioServerParameters(command=sys.executable,args=args,cwd=tmp_path,env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools=(await client.list_tools()).tools
        assert tools and all(t.annotations and t.annotations.readOnlyHint is True for t in tools)
        read="show_life_card" if alpha else "list_lives"
        assert not (await client.call_tool(read,{})).isError
        before={str(p.relative_to(tmp_path)):p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
        for name in ["start_life","start_new_life","play_one_year","play_planned_year",
                     "new_life","resume_life","continue_as_heir","npc_agency_enable",
                     "shared_ambition_propose","relationship_journey_decide","step_year",
                     "author_event","restore","erase","reset"]:
            assert (await client.call_tool(name,{"confirmed":True,"revision":1})).isError
        after={str(p.relative_to(tmp_path)):p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
        assert before==after
