"""Real first-player handshake using an unlocked installed wheel's extra."""
import asyncio
import importlib.metadata
import os
from pathlib import Path
import tempfile
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import aetherweave

source = Path(sys.argv[1]).resolve()
package = Path(aetherweave.__file__).resolve()
assert package.is_relative_to(Path(sys.prefix).resolve())
assert not package.is_relative_to(source) and not Path.cwd().is_relative_to(source)
assert importlib.metadata.version("mcp").startswith("1.")

async def smoke():
    with tempfile.TemporaryDirectory() as directory:
        env = dict(os.environ, AETHERWEAVE_ALPHA_DB=str(Path(directory)/"synthetic.sqlite"))
        async with stdio_client(StdioServerParameters(command=sys.executable,args=[str(source/"integrations/chatgpt/server.py")],env=env)) as (r,w):
            async with ClientSession(r,w) as client:
                await client.initialize()
                names={tool.name for tool in (await client.list_tools()).tools}
                assert {"start_life","year_plan","inspect_contact","play_planned_year"} <= names
                async def call(name, **args):
                    result=await client.call_tool(name,args)
                    assert not result.isError,result
                    return result.structuredContent
                assert (await call("show_life_card"))["stage"]=="start"
                card=await call("start_life",seed=417)
                plan=await call("year_plan")
                chosen=next(c for c in plan["choices"] if c["id"].startswith("bond:"))
                next_card=await call("play_planned_year",revision=card["revision"],plan_id=chosen["id"])
                guide=(await call("year_plan"))["guide"]
                lead=guide["memory_lead"]
                recall=await call("inspect_contact",target_id=lead["target_id"],memory_year=lead["year"])
                assert lead["event_index"] in [m["event_index"] for m in recall["memories"]]
                assert next_card["year"]==card["year"]+1
                print("UNLOCKED MCP PASS:",importlib.metadata.version("mcp"),"first choice and exact memory")
asyncio.run(smoke())
