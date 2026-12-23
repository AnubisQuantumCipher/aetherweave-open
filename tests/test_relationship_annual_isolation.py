"""Annual automation must not bypass the negotiated journey authority.

These policy fixtures use a minimal journey shape; the separate lifecycle
suite verifies the typed persistent model, commits and actual transport.
"""
from types import SimpleNamespace
import random

from aetherweave.agents.dating_agent import DatingAgent, _eligible_npc_edges
from aetherweave.agents.family import FamilyAgent, _salient_npcs
from aetherweave.agents.npc_background_agent import NpcBackgroundAgent
from aetherweave.agents.social import SocialAgent
from aetherweave.models import Character, Relationship
from aetherweave.simulation.engine import create_initial_world
from aetherweave.simulation.events import EventCurator
from aetherweave.simulation.relationship_annual import (
    active_journey, allows_catalog_template, include_journey_participant,
    journey_pair, protected_participant,
)


def fixture(status="dating"):
    world = create_initial_world(42, ruleset_version=2)
    world.current_year = 2020
    pid = world.protagonist_id
    for cid in ("candidate", "other"):
        world.characters[cid] = Character(id=cid, name=cid, birth_year=1993)
        for a, b in ((pid, cid), (cid, pid)):
            world.graph.upsert(Relationship(from_id=a, to_id=b, affection=70,
                                          trust=80, salience=3.0))
    # This isolated test runs against the exact v014 base, before the typed
    # v015 field is merged. No fake journey is serialized or admitted.
    object.__setattr__(world, "relationship_journey", SimpleNamespace(
        protagonist_id=pid, participant_id="candidate", status=status))
    return world


def test_active_automation_fails_closed_without_abolishing_social_or_mortality(monkeypatch):
    w = fixture("committed")
    def forbidden(*args):
        raise AssertionError("legacy automatic transition attempted")
    family = FamilyAgent()
    monkeypatch.setattr(family, "_maybe_marriage", forbidden)
    monkeypatch.setattr(family, "_maybe_child", forbidden)
    mortality = []
    monkeypatch.setattr(family, "_tick_npc_mortality",
                        lambda *args: mortality.append(True) or [])
    assert family.tick(w,w.current_year,lambda _: random.Random(0)) == []
    assert mortality == [True]
    w.protagonist().values_alignment["marriage_year"] = 2019.
    assert family.tick(w,w.current_year,lambda _: random.Random(0)) == []
    dating = DatingAgent()
    assert dating.tick(w,w.current_year,forbidden) == []
    social = SocialAgent()
    assert social._maybe_seed_romance(w,w.current_year,random.Random(1)) is None
    social_ties = []
    monkeypatch.setattr(social,"_maybe_form_new_ties",lambda *args: social_ties.append(True) or [])
    social.tick(w,w.current_year,lambda _: random.Random(1))
    assert social_ties == [True]
    assert active_journey(w)


def test_npc_background_keeps_work_but_not_anonymous_family_formation(monkeypatch):
    w=fixture()
    from aetherweave.agents import npc_background_agent as npc_module
    monkeypatch.setattr(npc_module,"_NPC_MARRIAGE_ANNUAL_PROB",1.)
    agent=NpcBackgroundAgent()
    seen=[]
    monkeypatch.setattr(agent,"_npc_career_tick",lambda npc,*args: seen.append(npc.id))
    agent.tick(w,w.current_year,lambda _:random.Random(0))
    assert "candidate" in seen
    assert "marriage_year" not in w.characters["candidate"].values_alignment
    assert "marriage_year" in w.characters["other"].values_alignment
    assert protected_participant(w,"candidate") and not protected_participant(w,"other")


def test_terminal_pair_not_resurrected_but_other_relationships_remain_possible():
    w=fixture("declined")
    assert not active_journey(w)
    assert journey_pair(w,w.protagonist_id,"candidate")
    assert not protected_participant(w,"candidate")
    eligible={cid for cid,_ in _eligible_npc_edges(w,w.current_year)}
    assert "candidate" not in eligible and "other" in eligible
    # A successor is not the former journey's participant or protagonist.
    w.protagonist_id="other"
    assert not journey_pair(w,"other","candidate")


def test_catalog_never_invents_relationship_milestones_for_negotiated_life():
    w=fixture()
    curator=EventCurator()
    blocked={"teen_first_heartbreak","ya_serious_relationship","mid_marriage",
             "mid_divorce","late_lost_partner","late_grandchild"}
    assert all(not allows_catalog_template(w,tid) for tid in blocked)
    assert all(allows_catalog_template(w,tpl.id) for tpl in curator._eligible(w,25))
    assert any(tpl.id=="mid_marriage" for tpl in curator.catalog())
    assert not any(tpl.id in blocked for tpl in curator._eligible(w,25))
    object.__setattr__(w,"relationship_journey",None)
    assert allows_catalog_template(w,"mid_marriage")


def test_bounded_npc_cohort_preserves_shared_goal_participant_and_romance():
    w=fixture()
    w.characters["candidate"].birth_year=1993
    selected=[w.characters["other"],w.characters[f"mother_of_{w.protagonist_id}"]]
    object.__setattr__(w,"shared_ambition",SimpleNamespace(status="active",
        current_terms=SimpleNamespace(protagonist_id=w.protagonist_id,
                                      participant_id="other")))
    ids=[c.id for c in include_journey_participant(w,selected,2)]
    assert ids==["other","candidate"]
    # No duplicates on retry, no extra slot when cap = 0.
    selected=include_journey_participant(w,selected,2)
    assert include_journey_participant(w,selected,2)==selected
    assert include_journey_participant(w,[],0)==[]
