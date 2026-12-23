"""Exercise registered local game writes over stdio using disposable data only."""
import asyncio
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root / "src"), str(root / "integrations/chatgpt")]
from aetherweave import authority
from test_legacy import LegacyTest

if not __debug__ or authority.PROFILE != sys.argv[2]:
    raise SystemExit("wrong build or assertions disabled")


async def exercise(home):
    env = {"HOME": str(home), "XDG_DATA_HOME": str(home), "PYTHONPATH": str(root / "src"),
           "PYTHONDONTWRITEBYTECODE": "1"}
    params = StdioServerParameters(command=sys.executable, cwd=home,
        args=["-B", "-m", "aetherweave.mcp_server"], env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()

        async def call(name, *, error=False, **args):
            response = await client.call_tool(name, args)
            assert bool(response.isError) == error, (name, response)
            return response.structuredContent

        names = {t.name for t in (await client.list_tools()).tools}
        assert {"start_new_life", "play_planned_year", "continue_as_heir"} <= names
        assert not names.intersection({"step_year", "play_turn", "author_event", "continue_as_child"})
        life = (await call("start_new_life", seed=178))["life_id"]
        folder = home / "AetherWeave/lives"
        file = folder / f"{life}.json"
        before = file.read_bytes()
        choices = await call("year_plan", life_id=life)
        offer = dict(life_id=life, revision=choices["revision"], plan_id=choices["choices"][0]["id"])
        await call("play_planned_year", error=True, **offer)
        assert file.read_bytes() == before
        assert (await call("play_planned_year", confirmed=True, **offer))["world_year"] == 2001
        committed = file.read_bytes()
        await call("play_planned_year", error=True, confirmed=True, **offer)
        assert file.read_bytes() == committed != before
        print("PASS", authority.PROFILE, "registered local MCP genesis, confirmation, offered year, stale replay")
        parent, children = LegacyTest().fixture()
        old = parent.model_dump_json().encode()
        path = folder / "synthetic_parent.json"
        path.write_bytes(old)
        decision = await call("eligible_children", life_id=path.stem)
        assert decision["can_continue"]
        fork = dict(life_id=path.stem, revision=decision["revision"], child_id=children[0].id)
        await call("continue_as_heir", error=True, **fork)
        receipt = await call("continue_as_heir", confirmed=True, **fork)
        heir = folder / (receipt["life_id"] + ".json")
        sealed = heir.read_bytes()
        child = json.loads(sealed)
        assert child["current_year"] == parent.current_year
        assert child["protagonist_id"] == children[0].id
        await call("continue_as_heir", error=True, confirmed=True, **fork)
        assert path.read_bytes() == old and heir.read_bytes() == sealed
        print("PASS", authority.PROFILE, "confirmed independent successor, immutable parent, duplicate refused")


with TemporaryDirectory() as temp:
    asyncio.run(exercise(Path(temp)))
