"""Disposable deterministic lives, never the live game."""
import pytest
from aetherweave.models.state import Character, WorldState
from aetherweave.models.relationships import Relationship
from aetherweave.models.career import Occupation
from aetherweave.models.money import verify_transition as verify_money
from aetherweave.simulation import shared_journeys as s, living_relationships as r, relationship_journey as j


def fixture(dating=True):
    p=Character(id="p",name="Player",birth_year=1975,is_protagonist=True)
    n=Character(id="n",name="Companion",birth_year=1977)
    w=WorldState(seed=47,current_year=2000,protagonist_id="p",characters={"p":p,"n":n},schema_version=2)
    p.finances.post("liquid_savings",credit=2_000_000)
    p.career.current_occupation=Occupation(title="Developer",sector="tech",income=65_000.)
    p.career.performance_score=.70
    for a,b in [("p","n"),("n","p")]:
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=80.,affection=65.,last_interact_year=2000))
    if dating:
        r.interact(w,"n","appreciate")
        q=j.preview(w,"n","invite_date");j.decide(w,"n","invite_date",q["offer_digest"])
    return w


def travel(w, **kw):
    args={"target_id":"n","days":30,"scope":"international","mode":"date","budget_cents":1_500_000,**kw}
    q=s.preview(w,**args)
    return q,s.decide(w,**args,offer_digest=q["offer_digest"])


def test_international_month_accepted_exact_quote_and_history():
    w=fixture();before=w.model_copy(deep=True)
    args={"target_id":"n","days":30,"scope":"international","mode":"date","budget_cents":1_500_000}
    q=s.preview(w,**args);pref=s.preferences(w,"n","international")
    assert q["response"]=="accept" and q["destination"]==pref["destination"]
    assert q["quoted_cents"]==sum(q["cost_breakdown"].values())
    assert q["leave"]["player"]["workdays_requested"]==22 and q["leave"]["player"]["approved"]
    assert w.model_dump_json()==before.model_dump_json()
    e=s.decide(w,**args,offer_digest=q["offer_digest"])
    assert e.tags[:3]==["shared_journey","travel","completed"]
    assert e.impacts["days"]==30 and e.impacts["player_leave_days"]==22
    assert e.impacts["spent_cents"]==q["quoted_cents"]
    assert w.current_year==before.current_year and w.relationship_journey==before.relationship_journey
    assert w.protagonist().finances.cents("liquid_savings")==before.protagonist().finances.cents("liquid_savings")-q["quoted_cents"]
    assert w.characters["n"].finances==before.characters["n"].finances
    assert w.protagonist().health.stress_load<before.protagonist().health.stress_load
    assert w.event_log[-2].actor_id=="n" and e.cause_id==len(w.event_log)-2
    assert all(s._mem_link(w,pid,e,len(w.event_log)-1) for pid in ("p","n"))
    verify_money(before,w);s.verify_transition(before,w,"shared_journey_decide",{**args,"offer_digest":q["offer_digest"]})
    restored=WorldState.model_validate_json(w.model_dump_json());s.validate_committed_world(restored)
    assert restored.model_dump_json()==w.model_dump_json()
    assert s.status(restored)["days_used"]==30 and s.status(restored)["workdays_used"]==22
    raw=w.model_dump_json()
    with pytest.raises(ValueError):s.decide(w,**args,offer_digest=q["offer_digest"])
    assert raw==w.model_dump_json()


@pytest.mark.parametrize("defect,reason", [
    ("budget","budget_exceeded"),("performance","player_leave_denied"),
    ("partner_job","companion_leave_denied"),("trust","low_trust"),
    ("short","shorter_trip_preferred"),("health","health_or_rest"),("school","school_obligations")
])
def test_independent_refusal_and_alternative_no_spend(defect,reason):
    w=fixture(); args={}
    if defect=="budget":args["budget_cents"]=1
    elif defect=="performance":w.protagonist().career.performance_score=.1
    elif defect=="partner_job":
        w.characters["n"].career.current_occupation=Occupation(title="Clerk",sector="service",income=20_000.)
        w.characters["n"].career.performance_score=.2
    elif defect=="trust":w.graph.get("n","p").trust=15.
    elif defect=="short":w.graph.get("n","p").trust=30.
    elif defect=="health":w.characters["n"].health.vitality=25.
    else:
        w.characters["n"].education_record.college_enrolled=True
        w.characters["n"].education_record.college_years=2
    before=w.model_copy(deep=True)
    q,e=travel(w,**args)
    assert q["response"] in ("decline","alternative") and q["reason"]==reason
    assert e.tags[2]=="response" and not e.impacts
    assert w.model_dump(exclude={"event_log"})==before.model_dump(exclude={"event_log"})
    assert s.status(w)["days_used"]==0


def test_shared_time_and_leave_cap_retained_through_restart():
    w=fixture()
    assert travel(w)[0]["response"]=="accept"
    w=WorldState.model_validate_json(w.model_dump_json())
    assert travel(w,days=30)[0]["reason"]=="player_leave_denied"
    assert travel(w,days=3,scope="local")[0]["response"]=="accept"
    assert s.status(w)["days_used"]==33 and s.status(w)["workdays_used"]==25
    # explicit year changes via authority elsewhere; prior ledger no longer consumes year
    w.current_year+=1
    q=s.preview(w,"n",30,"local","date",1_500_000)
    assert q["response"]=="accept"


@pytest.mark.parametrize("scope",["local","domestic","international"])
def test_independent_preferences_and_solo(scope):
    w=fixture(False);w.characters["n"].traits.extraversion=2.
    a=s.preferences(w,"n",scope)
    assert a==s.preferences(w,"n",scope)
    assert a["experiences"] and "not a remembered" in a["basis"]
    q,e=travel(w,target_id="p",days=5,scope=scope,mode="solo")
    assert q["response"]=="accept" and e.involved==["p"]
    assert w.event_log[-2].actor_id is None and not e.impacts["trust_delta"]
    assert e.impacts["spent_cents"]==sum(q["cost_breakdown"].values())


def test_social_trip_without_romantic_implication():
    w=fixture(False); q,e=travel(w,days=5,mode="social")
    assert q["response"]=="accept" and not w.relationship_journey
    assert e.tags[3]=="social"


def test_can_propose_while_dating_but_not_force_acceptance():
    w=fixture();travel(w)
    before=w.model_copy(deep=True);q=s.preview_proposal(w,"n")
    assert q["reason"]=="relationship_not_committed" and q["response"]=="decline"
    assert w.model_dump_json()==before.model_dump_json()
    e=s.decide_proposal(w,"n",q["offer_digest"])
    assert e.actor_id=="n" and e.tags[7]=="decline"
    assert w.model_dump(exclude={"event_log"})==before.model_dump(exclude={"event_log"})
    assert s.status(w)["engagement"] is None
    s.verify_transition(before,w,"marriage_proposal_decide",{"target_id":"n","offer_digest":q["offer_digest"]})


def test_independent_positive_engagement_without_wedding():
    w=fixture()
    # Actual journey engine requires later positive contact to commit.
    w.current_year+=1;r.interact(w,"n","appreciate")
    q=j.preview(w,"n","commit_relationship")
    assert q["response"]=="accept"
    j.decide(w,"n","commit_relationship",q["offer_digest"])
    assert travel(w)[0]["response"]=="accept"
    before=w.model_copy(deep=True);proposal=s.preview_proposal(w,"n")
    assert proposal["response"]=="accept",proposal
    assert proposal["quoted_cents"]==0 and not proposal["is_marriage"]
    e=s.decide_proposal(w,"n",proposal["offer_digest"])
    assert e.tags[7]=="accept" and e.actor_id=="n"
    assert w.model_dump(exclude={"event_log"})==before.model_dump(exclude={"event_log"})
    s.verify_transition(before,w,"marriage_proposal_decide",{"target_id":"n","offer_digest":proposal["offer_digest"]})
    restored=WorldState.model_validate_json(w.model_dump_json())
    assert s.status(restored)["engagement"]["event_index"]==len(w.event_log)-1
    assert "marriage_year" not in restored.protagonist().values_alignment
    with pytest.raises(ValueError):s.preview_proposal(restored,"n")


@pytest.mark.parametrize("defect",["minor","kin","dead","unknown","invalid_budget","invalid_days","stale","nojourney"])
def test_invalid_travel_fails_closed(defect):
    w=fixture();args={"target_id":"n","days":30,"scope":"international","mode":"date","budget_cents":1_500_000}
    q=s.preview(w,**args)
    if defect=="minor":w.characters["n"].birth_year=1990
    elif defect=="kin":w.graph.get("p","n").history.append({"kind":"parent_child","year":1980})
    elif defect=="dead":w.characters["n"].death_year=1999
    elif defect=="unknown":args["target_id"]="fake"
    elif defect=="invalid_budget":args["budget_cents"]=True
    elif defect=="invalid_days":args["days"]=31
    elif defect=="stale":w.graph.get("n","p").trust-=1.
    else:w=fixture(False)
    raw=w.model_dump_json()
    with pytest.raises(ValueError):s.decide(w,**args,offer_digest=q["offer_digest"])
    assert raw==w.model_dump_json()


@pytest.mark.parametrize("defect",["orphan","actor","amount","duration","leave","destination","proof"])
def test_tampered_travel_receipts_rejected(defect):
    w=fixture();travel(w)
    if defect=="orphan":w.event_log.pop(-2)
    elif defect=="actor":w.event_log[-2].actor_id="p"
    elif defect=="amount":w.event_log[-1].impacts["spent_cents"]+=1.
    elif defect=="duration":w.event_log[-1].impacts["days"]+=1.
    elif defect=="leave":w.event_log[-1].impacts["player_leave_days"]=45.
    elif defect=="destination":w.event_log[-1].tags[4]="foreign_fake"
    else:w.event_log[-1].cause_id=0
    with pytest.raises(ValueError):s.validate_committed_world(w)


def test_same_year_death_and_successor_retains_history_not_consent():
    from aetherweave.models.state import Event
    w=fixture();travel(w)
    old=w.model_copy(deep=True)
    w.protagonist().death_year=w.current_year
    w.event_log.append(Event(year=w.current_year,category="health",title="Death",description="Died",
                   involved=["p"],tags=["death"],origin="rule:engine"))
    j.close_invalid(w,cause_id=len(w.event_log)-1)
    w.current_year+=1
    w.characters["h"]=Character(id="h",name="Heir",birth_year=1985,is_protagonist=True)
    w.characters["p"].is_protagonist=False
    w.protagonist_id="h"
    restored=WorldState.model_validate_json(w.model_dump_json())
    s.validate_committed_world(restored)
    s.verify_transition(old,restored,"continue_as_heir",{})
    assert restored.event_log[:len(old.event_log)]==old.event_log
    assert s.status(restored)["protagonist_id"]=="h" and s.status(restored)["engagement"] is None
    assert s.status(restored)["days_used"]==0
    with pytest.raises(ValueError):s.preview_proposal(restored,"n")


def test_historical_memory_removed_refuses():
    w=fixture();travel(w)
    w.characters["n"].memories.pop()
    with pytest.raises(ValueError,match="participant travel memory"):s.validate_committed_world(w)


def test_recognizable_foreign_preference_excludes_named_home_country():
    w=fixture()
    choices=s.preferences(w,"n","international")
    assert choices["destination_name"] in {"Kyoto, Japan","Lisbon, Portugal","Reykjavik, Iceland","Cape Town, South Africa"}
    w.characters["n"].location_id="kyoto"
    q=s.preferences(w,"n","international")
    assert q["destination"]!="foreign_heritage" and all(x["id"]!="foreign_heritage" for x in q["alternatives"])


def test_shorter_leave_alternative_obeys_actual_remaining_capacity():
    w=fixture()
    w.protagonist().career.performance_score=.1
    q=s.preview(w,"n",30,"international","date",1_500_000)
    assert q["reason"]=="player_leave_denied" and q["alternative_days"]
    shorter=s.preview(w,"n",q["alternative_days"][0],"international","date",1_500_000)
    assert shorter["response"]=="accept"


def test_month_companion_leave_offers_largest_feasible_duration_and_week():
    w=fixture()
    n=w.characters["n"]
    n.career.current_occupation=Occupation(title="Clerk",sector="service",income=42_000.)
    n.career.performance_score=.35
    q=s.preview(w,"n",30,"international","date",1_500_000)
    assert q["reason"]=="companion_leave_denied" and q["leave"]["companion"]["capacity_workdays"]==19
    assert q["alternative_days"]==[26,7]
    for d in q["alternative_days"]:
        assert s.preview(w,"n",d,"international","date",1_500_000)["response"]=="accept"
    assert s.preview(w,"n",27,"international","date",1_500_000)["response"]=="alternative"
    n.health.vitality=20.
    assert s.preview(w,"n",30,"international","date",1_500_000)["alternative_days"]==[]
