"""Disposable non-kin dating pair for staged Worker tests only."""
import hashlib
import json

from continuity import Session
from engine_case import validate_portable
from aetherweave.models.relationships import Relationship
from aetherweave.models.state import Character, WorldState
from aetherweave.simulation import living_relationships, relationship_journey


def sample():
    player = Character(id="p", name="Player", birth_year=1975, is_protagonist=True)
    friend = Character(id="n", name="Companion", birth_year=1977)
    world = WorldState(seed=47, current_year=2000, protagonist_id="p",
                       characters={"p": player, "n": friend}, schema_version=2)
    player.finances.post("liquid_savings", credit=2_000_000)
    for src, dst in (("p", "n"), ("n", "p")):
        world.graph.upsert(Relationship(from_id=src, to_id=dst, trust=80.,
                                       affection=65., last_interact_year=2000))
    living_relationships.interact(world, "n", "appreciate")
    q = relationship_journey.preview(world, "n", "invite_date")
    relationship_journey.decide(world, "n", "invite_date", q["offer_digest"])
    active, _ = Session(world=world, revision=1).payloads()
    cp = json.dumps({"active": active, "paused": None})
    validate_portable(cp, 1)
    return dict(format="aetherweave-save", version=1, revision=1, checkpoint=cp,
                checkpoint_sha256=hashlib.sha256(cp.encode()).hexdigest())


if __name__ == "__main__":
    print(json.dumps(sample()))
