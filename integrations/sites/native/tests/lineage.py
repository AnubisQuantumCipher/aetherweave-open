"""Compressed lifespans and synthetic kinship for a storage test only."""
import hashlib
import json
from aetherweave.models import Character, Event, Relationship, WorldState
from continuity import Session
from engine_case import validate_portable

world = WorldState(seed=42,current_year=2000,schema_version=2,protagonist_id="g0")
for i in range(11):
    cid = f"g{i}"
    birth = 1880 + 2*i
    world.characters[cid] = Character(id=cid,name=f"Generation {i}",birth_year=birth,is_protagonist=i==0)
    if i:
        prev = f"g{i-1}"
        for a,b,k in [(prev,cid,"parent_child")]:
            world.graph.upsert(Relationship(from_id=a,to_id=b,salience=0.,history=[dict(year=birth,kind=k)]))
for j in range(22):
    nid=f"peer{j}"
    world.characters[nid]=Character(id=nid,name=nid,birth_year=1970)
    for i in range(11):
        world.graph.upsert(Relationship(from_id=f"g{i}",to_id=nid,salience=9.,last_interact_year=2000))
for person in world.characters.values(): person.finances.liquid_savings=100000.
def checkpoint():
    return json.dumps(dict(active=Session(world=world,revision=999).model_dump_json(),paused=None),separators=(",",":"))
for i in range(5000):
    world.event_log.append(Event(year=1999,category="family",title=f"Fixture {i}",description="Synthetic history for restart and indexing. "*3,involved=["g0"],origin="rule:fixture"))
    if i%20==0 and len(checkpoint())>1070000:
        break
cp=checkpoint()
validate_portable(cp,999)
print(json.dumps(dict(format="aetherweave-save",version=1,revision=999,checkpoint=cp,checkpoint_sha256=hashlib.sha256(cp.encode()).hexdigest())))
