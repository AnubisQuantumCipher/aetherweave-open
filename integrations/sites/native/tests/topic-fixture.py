"""Synthetic engine-writer fixture only, not a live save."""
import hashlib
import json
from random import Random

from aetherweave.agents.npc_background_agent import NpcBackgroundAgent, _npc_child_event
from aetherweave.simulation.engine import create_initial_world
from aetherweave.simulation.events import EventCurator
from continuity import Session
from engine_case import validate_portable

world = create_initial_world(42)
world.current_year += 3
mother = world.characters["mother_of_prot_42"]
child = NpcBackgroundAgent()._maybe_npc_child(world, mother, world.current_year, Random(31))
assert child
template = next(t for t in EventCurator().catalog() if t.id == "childhood_bullied")
world.event_log.extend([
    EventCurator._render(world, 8, template),
    _npc_child_event(world, world.current_year, mother, child),
])
state = Session(world=world, revision=9)
active, paused = state.payloads()
cp = json.dumps({"active": active, "paused": None}, ensure_ascii=False, separators=(",", ":"))
card = validate_portable(cp, 9)
print(json.dumps({"format":"aetherweave-save","version":1,"revision":9,"checkpoint":cp,
 "checkpoint_sha256":hashlib.sha256(cp.encode()).hexdigest(),"card":card,
 "baby":child.name.split()[0],"contact":mother.id},ensure_ascii=False))
