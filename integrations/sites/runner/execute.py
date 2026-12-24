"""Drive the existing Python MCP simulator on an isolated checkpoint. No live save."""
import argparse, asyncio, json, os, sqlite3, sys, tempfile, hashlib
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

ACTIONS={"start_life","play_one_year","new_life","resume_life","continue_as_heir","choose_legacy","answer_family_offer","relationship_interact","play_planned_year"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def read_checkpoint(db):
    with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as c:
        require(c.execute("PRAGMA quick_check").fetchone()==("ok",),"SQLite integrity check failed")
        a=c.execute("SELECT data FROM aetherweave_alpha_v1 WHERE id=1").fetchone()
        p=c.execute("SELECT data FROM aetherweave_paused_v1 WHERE id=1").fetchone()
    require(a is not None,"Missing active life")
    return json.dumps({"active":a[0],"paused":p[0] if p else None},ensure_ascii=False,separators=(",",":"))
def restore_checkpoint(db,checkpoint):
    x=json.loads(checkpoint)
    require(set(x)=={"active","paused"} and type(x["active"]) is str and (x["paused"] is None or type(x["paused"]) is str),"Invalid checkpoint")
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE aetherweave_alpha_v1(id INTEGER PRIMARY KEY CHECK(id=1),data TEXT NOT NULL)")
        c.execute("CREATE TABLE aetherweave_paused_v1(id INTEGER PRIMARY KEY CHECK(id=1),data TEXT NOT NULL)")
        c.execute("INSERT INTO aetherweave_alpha_v1 VALUES(1,?)",(x["active"],))
        if x["paused"] is not None:c.execute("INSERT INTO aetherweave_paused_v1 VALUES(1,?)",(x["paused"],))
async def run(root,job):
    require(set(job)=={"job_id","action","args","base_revision","checkpoint","checkpoint_sha256"} and job["action"] in ACTIONS,"Unknown job")
    require(type(job["base_revision"]) is int and 0<=job["base_revision"]<=999,"Invalid revision")
    with tempfile.TemporaryDirectory(prefix="aetherweave-sites-") as t:
        db=Path(t)/"save.sqlite"
        if job["checkpoint"] is not None:
            require(hashlib.sha256(job["checkpoint"].encode()).hexdigest()==job["checkpoint_sha256"],"Checkpoint digest mismatch")
            restore_checkpoint(db,job["checkpoint"])
        else:require(job["base_revision"]==0 and job["action"]=="start_life","Only start may omit a checkpoint")
        env={**os.environ,"PYTHONPATH":str(root/"src"),"AETHERWEAVE_ALPHA_DB":str(db),"AETHERWEAVE_MCP_LEGACY_CARD":"1","PYTHONDONTWRITEBYTECODE":"1"}
        args=StdioServerParameters(command=sys.executable,args=[str(root/"integrations/chatgpt/server.py")],env=env)
        async with stdio_client(args) as (r,s):
            async with ClientSession(r,s) as session:
                await session.initialize()
                if job["checkpoint"] is not None:
                    before=await session.call_tool("show_life_card",{})
                    require(not before.isError and before.structuredContent.get("revision")==job["base_revision"],"Checkpoint revision mismatch")
                reply=await session.call_tool(job["action"],job["args"])
                require(not reply.isError,"Simulation refused the decision")
                card=reply.structuredContent
                require(card["revision"]==job["base_revision"]+1,"Engine did not advance exactly one revision")
                if job["action"] in {"play_one_year","play_planned_year"}:
                    require(card["year"]==before.structuredContent["year"]+1,"Engine did not advance exactly one year")
                if job["action"]=="relationship_interact":
                    require(card["year"]==before.structuredContent["year"],"Relationship action advanced year")
                state=read_checkpoint(db)
                return {"job_id":job["job_id"],"base_revision":job["base_revision"],"checkpoint":state,"card":card}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--game-root",type=Path,required=True);args=p.parse_args()
    print(json.dumps(asyncio.run(run(args.game_root.resolve(),json.load(sys.stdin))),ensure_ascii=False,separators=(",",":")))
