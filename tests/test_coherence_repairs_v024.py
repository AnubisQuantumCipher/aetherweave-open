"""Concrete player-facing coherence failures discovered by independent gameplay.

The corrected rules reject invented fatalities and allow existing organic dating
to become a revision-checked explicit journey with independent consent.
"""
import random

import pytest

from aetherweave.agents.dating_agent import DatingAgent
from aetherweave.agents.funeral_agent import FuneralAgent
from aetherweave.agents.grief_agent import GriefAgent
from aetherweave.models import Character, Event, Relationship, WorldState
from aetherweave.simulation import relationship_journey as journey
from aetherweave.simulation.events import EventCurator


def sample_world():
    p=Character(id="p",name="Player",birth_year=1980,is_protagonist=True)
    n=Character(id="n",name="Dalia",birth_year=1981)
    w=WorldState(seed=513,current_year=2000,protagonist_id="p",characters={"p":p,"n":n},schema_version=2)
    for a,b in (("p","n"),("n","p")):
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=65.,affection=60.,salience=3.0,last_interact_year=2000))
    return w


def schedule_organic_date(w):
    # Actual DatingAgent code, not a bare marker or invented story.
    actual=DatingAgent()._maybe_start_dating(w,w.current_year,random.Random(0))
    assert actual is not None and actual.involved==["n"]
    w.event_log.append(actual)
    return actual


def test_catalog_v2_never_rolls_abstract_parent_or_partner_deaths_v1_retains():
    w=sample_world()
    cur=EventCurator()
    assert "ya_lost_parent" not in {t.id for t in cur._eligible(w,20)}
    assert "late_lost_partner" not in {t.id for t in cur._eligible(w,78)}
    w.schema_version=1
    assert "ya_lost_parent" in {t.id for t in cur._eligible(w,20)}
    assert "late_lost_partner" in {t.id for t in cur._eligible(w,78)}


@pytest.mark.parametrize("origin,tags",[
    ("rule:curator",["family","loss","grief","trauma"]),
    ("authored",["loss","divorce"]),
    ("agent:grief",["loss","grief"]),
])
def test_funeral_requires_recorded_death_not_loss_labels(origin,tags):
    w=sample_world()
    w.event_log.append(Event(year=2000,category="family",title="Lost a parent",
        description="The phone call came on an ordinary morning.",
        involved=["n"],origin=origin,tags=tags))
    assert w.characters["n"].death_year is None
    assert FuneralAgent().tick(w,2000,lambda _:random.Random(0))==[]


def test_funeral_links_specific_actual_grief_and_is_idempotent():
    w=sample_world();w.characters["n"].death_year=1999
    grief=GriefAgent().tick(w,2000,lambda _:random.Random(0))
    assert len(grief)==1
    w.event_log.extend(grief)
    agent=FuneralAgent()
    event,=agent.tick(w,2000,lambda _:random.Random(0))
    assert event.involved==["p","n"] and event.actor_id=="p" and event.cause_id==0
    assert "Dalia" in event.description and event.origin=="agent:funeral"
    w.event_log.append(event)
    assert agent.tick(w,2000,lambda _:random.Random(0))==[]


def test_exact_organic_partner_can_acknowledge_and_enter_explicit_journey():
    w=sample_world();source=schedule_organic_date(w)
    before=w.model_copy(deep=True)
    offer=journey.preview(w,"n","invite_date")
    assert offer["response"]=="accept" and offer["existing_recorded_romance"]
    assert offer["evidence_index"]==0
    assert w.model_dump()==before.model_dump()
    response=journey.decide(w,"n","invite_date",offer["offer_digest"])
    assert "acknowledgment" in response.description
    assert w.current_year==before.current_year
    assert w.relationship_journey.status=="dating"
    assert w.event_log[0]==source
    assert w.event_log[1].cause_id==0 and w.event_log[2].cause_id==1
    journey.verify_journey_transition(before,w,"relationship_journey_decide")
    restored=WorldState.model_validate_json(w.model_dump_json())
    journey.validate_committed_world(restored)
    # Actual later positive event is still required to progress commitment.
    w.current_year+=1
    assert journey.preview(w,"n","commit_relationship")["response"]=="refuse"
    from aetherweave.simulation import living_relationships
    living_relationships.interact(w,"n","appreciate")
    new=journey.preview(w,"n","commit_relationship")
    assert new["response"]=="accept"
    journey.decide(w,"n","commit_relationship",new["offer_digest"])
    assert w.relationship_journey.status=="committed"


@pytest.mark.parametrize("defect",["bare-marker","wrong-target","competing","marriage","minor","ended"])
def test_adoption_never_overrides_evidence_safety_or_competing_partnership(defect):
    w=sample_world();schedule_organic_date(w)
    if defect=="bare-marker":w.event_log=[]
    elif defect=="wrong-target":w.event_log[0].involved=["p"]
    elif defect=="competing":
        w.characters["other"]=Character(id="other",name="Other",birth_year=1980)
        w.graph.upsert(Relationship(from_id="n",to_id="other",history=[{"year":1999,"kind":"romance"}]))
    elif defect=="marriage":w.graph.get("n","p").history.append({"year":2000,"kind":"marriage"})
    elif defect=="minor":w.characters["n"].birth_year=1983
    else:
        # An older still-open marker in the reverse direction does not authorize
        # resurrecting a romance expressly ended in the latest agent record.
        w.graph.get("n","p").history.append({"year":1999,"kind":"dating"})
        e=DatingAgent._dissolve(w,"n",w.graph.get("p","n"),2000)
        w.event_log.append(e)
    raw=w.model_dump_json()
    with pytest.raises(ValueError):
        journey.preview(w,"n","invite_date")
    assert raw==w.model_dump_json()


def test_existing_partner_can_decline_independently_without_creating_date():
    w=sample_world();schedule_organic_date(w);w.graph.get("n","p").trust=5.
    offer=journey.preview(w,"n","invite_date")
    assert offer["existing_recorded_romance"] and offer["response"]=="decline"
    before=w.model_copy(deep=True)
    journey.decide(w,"n","invite_date",offer["offer_digest"])
    assert w.relationship_journey.status=="declined"
    journey.verify_journey_transition(before,w,"relationship_journey_decide")


def test_positive_completed_travel_requires_specific_linked_npc_memory():
    # Complete portable evidence is validated in shared_journeys itself;
    # relationship qualification independently additionally requires a
    # specifically linked positive NPC memory, not a paid gift or a quote.
    from aetherweave.models.state import Memory
    w=sample_world()
    event=Event(year=2000,category="social",title="Travel completed",
        description="Shared journey completed",involved=["p","n"],actor_id="p",
        origin="rule:shared_journeys",tags=["shared_journey","travel","completed"],
        impacts={"enjoyment":0.8})
    w.event_log.append(event)
    assert not journey._positive(w,0,"p","n")
    w.characters["n"].memories.append(Memory(year=2000,text=event.description,
        valence=0.8,salience=2.0,involved=["p","n"],
        tags=["shared_journey","completed","event_index:0"]))
    assert journey._positive(w,0,"p","n")
    w.characters["n"].memories[0].tags[-1]="event_index:1"
    assert not journey._positive(w,0,"p","n")


def test_withdrawing_adopted_social_partner_closes_legacy_marker_without_rewriting_history():
    # Genuine social agent bootstrap renders an organic relationship event.
    from aetherweave.agents.social import SocialAgent
    from aetherweave.agents.family import _current_partner_id,known_union_partners
    w=sample_world()
    agent=SocialAgent()
    class Bootstrap(random.Random):
        def random(self):
            return 0.01
    event=agent._maybe_seed_romance(w,2000,Bootstrap(2))
    assert event is not None
    target=event.involved[0]
    w.event_log.append(event)
    # Generated partner must be adult for adoption.
    assert w.current_year-w.characters[target].birth_year>=18
    offer=journey.preview(w,target,"invite_date")
    assert offer["existing_recorded_romance"] and offer["response"]=="accept"
    journey.decide(w,target,"invite_date",offer["offer_digest"])
    before=w.model_copy(deep=True)
    offer=journey.preview(w,target,"withdraw")
    journey.decide(w,target,"withdraw",offer["offer_digest"])
    assert w.event_log[:len(before.event_log)]==before.event_log
    journey.verify_journey_transition(before,w,"relationship_journey_decide")
    assert _current_partner_id(w) is None
    assert target not in known_union_partners(w,"p")
    assert not journey.recorded_commitment_contacts(w,"p")


@pytest.mark.parametrize("defect",["married-npc","married-player","competing-npc","competing-player","minor-player","no-reciprocal"])
def test_corrected_dating_agent_never_creates_conflicting_relationship(defect):
    w=sample_world()
    if defect=="married-npc":
        w.characters["n"].values_alignment["marriage_year"]=1999.
        w.characters["n"].values_alignment["npc_partner_hash"]=79732.
    elif defect=="married-player":
        w.protagonist().values_alignment["marriage_year"]=1999.
    elif defect in {"competing-npc","competing-player"}:
        w.characters["other"]=Character(id="other",name="Other",birth_year=1980)
        a="n" if defect=="competing-npc" else "p"
        w.graph.upsert(Relationship(from_id=a,to_id="other",history=[{"year":1999,"kind":"dating"}]))
    elif defect=="minor-player":w.protagonist().birth_year=1983
    else:w.graph.edges.pop(("n","p"))
    raw=w.model_dump_json()
    assert DatingAgent()._maybe_start_dating(w,w.current_year,random.Random(0)) is None
    assert raw==w.model_dump_json()


def test_corrected_organic_dating_protects_pair_from_background_or_second_romance():
    from aetherweave.agents.family import known_union_partners
    from aetherweave.agents.social import SocialAgent
    w=sample_world();schedule_organic_date(w)
    assert known_union_partners(w,"p")=={"n"}
    assert known_union_partners(w,"n")=={"p"}
    assert SocialAgent._has_romantic_partner(w)
    assert DatingAgent()._maybe_start_dating(w,w.current_year,random.Random(0)) is None
    # A genuine ending, not removal of historical records, releases the union.
    w.event_log.append(DatingAgent._dissolve(w,"n",w.graph.get("p","n"),2000))
    assert known_union_partners(w,"p")==set()
    assert known_union_partners(w,"n")==set()


def test_independent_player_seed_513_exact_route_preserves_truth():
    import sys
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(root/"integrations/sites/native/source"),str(root/"integrations/chatgpt")]
    import headless_api as api
    from continuity import Session
    token=api.current.set(Session())
    try:
        c=api.start_life(513)
        for plan in ("health_focus","bond:friend_0_of_prot_513","family_time","social_time","restore_balance"):
            c=api.play_planned_year(c["revision"],plan)
        offer=api.preview_living_moment("friend_0_of_prot_513",["walk","study"],"social",0)
        c=api.living_moment_decide(c["revision"],"friend_0_of_prot_513",["walk","study"],"social",0,offer["offer_digest"])
        for plan in ("learn:chess","social_time","health_focus","family_time","restore_balance","social_time",
                     "family_time","health_focus","education_study","education_work","career_push","financial_focus"):
            c=api.play_planned_year(c["revision"],plan)
        w=api.current.get().world
        assert c["revision"]==19 and w.current_year==2017
        assert w.characters["father_of_prot_513"].death_year is None
        assert w.characters["mother_of_prot_513"].death_year is None
        assert not any(e.title=="Lost a parent" or (e.title=="Funeral attended" and e.cause_id is None)
                       for e in w.event_log)
        # The baseline's exact dating event was invalid: Dalia already had a
        # persisted marriage_year from 2006. Neither her marriage nor an
        # invented explicit approval should be overwritten.
        dalia=w.characters["peer_2001_0"]
        assert dalia.values_alignment.get("marriage_year")==2006.0
        assert not any(e.origin=="agent:dating" and e.tags==["social","dating","dating_start"]
                       and dalia.id in e.involved for e in w.event_log)
        assert journey.invitation_blocker(w,dalia.id)
    finally:api.current.reset(token)


def test_corrected_catalog_audit_preserves_schema1_and_authority():
    from aetherweave.simulation.events import _V2_DOMAIN_ONLY, _V2_REFRASES, _V2_OMIT_IMPACTS
    curator=EventCurator()
    catalog={t.id:t for t in curator.catalog()}
    assert len(catalog)==68
    assert _V2_DOMAIN_ONLY.isdisjoint(_V2_REFRASES)
    assert set(_V2_DOMAIN_ONLY)|set(_V2_REFRASES)<=set(catalog)
    for identifier in sorted(_V2_DOMAIN_ONLY):
        t=catalog[identifier];w=sample_world()
        assert identifier not in {e.id for e in curator._eligible(w,t.age_min)}
        before=w.model_dump_json()
        with pytest.raises(ValueError):curator._fire(w,t.age_min,t)
        assert w.model_dump_json()==before
        w.schema_version=1
        historic=curator._fire(w,t.age_min,t)
        assert historic.title==t.title and historic.tags==t.tags
    for identifier in sorted(_V2_REFRASES):
        t=catalog[identifier];w=sample_world();before=w.model_dump()
        event=curator._fire(w,t.age_min,t)
        title,description,tags=_V2_REFRASES[identifier]
        assert event.title==title and event.title!=t.title
        assert event.description==description.format(name=w.protagonist().name,age=t.age_min)
        assert event.tags==list(tags)
        assert event.impacts=={k:v for k,v in t.impacts.items() if k not in _V2_OMIT_IMPACTS.get(identifier,set())}
        assert event.origin=="rule:curator"
        assert not set(event.impacts)&{"karma","money","income","salary","reputation","liquid_savings","annual_income"}
        # Storylet grants are the modeled quality mechanic; no unrelated
        # structural state is changed by rendering any reframed event.
        if not t.grants_qualities:assert w.model_dump()==before
        else:
            assert w.protagonist().qualities==t.grants_qualities
        w.schema_version=1
        historic=curator._render(w,t.age_min,t)
        assert historic.title==t.title and historic.tags==t.tags
        assert historic.description==t.description.format(name=w.protagonist().name,age=t.age_min)
        assert historic.impacts==t.impacts


@pytest.mark.parametrize("bias",[{},{"intensity_bias":1.0,"valence_bias":0.8}])
def test_both_curator_paths_never_emit_false_relationship_milestone(bias):
    from aetherweave.agents.events_curator import EventCuratorAgent
    class PickRelationship:
        def random(self):return 0.0
        def choices(self,eligible,**kwargs):
            return [next(t for t in eligible if t.id=="ya_serious_relationship")]
    w=sample_world();w.characters["p"].birth_year=1975;w.storyteller_bias=bias
    before=w.model_dump_json()
    event,=EventCuratorAgent().tick(w,w.current_year,lambda _:PickRelationship())
    assert event.title=="Reflected on lasting relationships"
    assert event.tags==["social","reflection"] and "shared future" in event.description
    assert not event.involved and event.actor_id is None and w.model_dump_json()==before
