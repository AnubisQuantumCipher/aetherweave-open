"""Bounded, fictional shared endeavors. No real travel, leave or ceremony.

A separate within-year duration ledger consumes calendar and employment leave
capacity without advancing the annual simulation clock. Quotes are immutable
catalog prices, not actual market rates. A proposal records independent
engagement consent, never a marriage or other change to legal/family status.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from typing import Literal

from aetherweave.models.family import FamilyTree, excludes_romance
from aetherweave.models.state import Event, Memory, WorldState
from aetherweave.simulation.life_context import derive_life_context
from aetherweave.simulation.relationship_journey import validate_world as validate_relationship

Scope = Literal["local", "domestic", "international"]
Mode = Literal["solo", "social", "date"]
ORIGIN = "rule:shared_journeys"
MAX_EVENTS = 20_000
MAX_PROPOSALS = 6
MAX_DAYS = 60
MAX_BUDGET_CENTS = 10_000_000
# id: (scope, display label, transport per person, room per night,
# meals per person/day, activities per person/day, experiences, preference axis)
DESTINATIONS = {
    "local_culture": ("local", "Hometown cultural retreat", 0, 5500, 3200, 1400, ["gallery visits", "local dining", "walking tours"], "culture"),
    "local_nature": ("local", "Nearby nature retreat", 0, 4000, 2800, 1200, ["nature walks", "picnic meals", "rest"], "nature"),
    "domestic_coast": ("domestic", "Domestic coastal town", 16000, 8500, 3800, 2000, ["beach walks", "coastal dining", "local markets"], "relax"),
    "domestic_city": ("domestic", "Domestic heritage city", 20000, 10000, 4200, 2500, ["museum visits", "historic walks", "cultural dining"], "culture"),
    "domestic_mountain": ("domestic", "Domestic mountain retreat", 18000, 7500, 3500, 2100, ["scenic walks", "mountain views", "quiet meals"], "nature"),
    "foreign_islands": ("international", "Reykjavik, Iceland", 65000, 10000, 4600, 3000, ["geothermal spa visit", "Icelandic dining", "coastal excursions"], "relax"),
    "foreign_heritage": ("international", "Kyoto, Japan", 85000, 11000, 4800, 3500, ["historic gardens", "Japanese dining", "heritage walks"], "culture"),
    "foreign_highlands": ("international", "Cape Town, South Africa", 75000, 9000, 4200, 2800, ["coastal viewpoints", "South African dining", "nature visits"], "nature"),
    "foreign_city": ("international", "Lisbon, Portugal", 80000, 10500, 5000, 3500, ["Fado performances", "street markets", "Portuguese art walks"], "social"),
}
# Where a real country appears explicitly in the canonical location string,
# it is not offered as an international destination. Older worlds only have
# fictional location IDs, so do not invent a home country for those worlds.
FOREIGN_HOME_MARKERS = {
    "foreign_islands": ("iceland", "reykjavik"),
    "foreign_heritage": ("japan", "kyoto"),
    "foreign_highlands": ("south africa", "cape town"),
    "foreign_city": ("portugal", "lisbon"),
}
TRAVEL_REASONS = {"ready", "low_trust", "health_or_rest", "player_leave_denied",
                  "companion_leave_denied", "school_obligations", "budget_exceeded",
                  "annual_duration_exhausted", "shorter_trip_preferred"}
PROPOSAL_REASONS = {"recorded_readiness", "relationship_not_committed",
                    "not_ready", "different_priorities", "insufficient_shared_history"}
PROPOSAL_ACCEPT = {"recorded_readiness"}


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def _rows(world):
    return [(i, e) for i, e in enumerate(world.event_log[:MAX_EVENTS]) if e.origin == ORIGIN]


def _used(world, person_id):
    """Past accepted travel, for this person and current year only."""
    days = leave = 0
    for _, e in _rows(world):
        if e.year != world.current_year or len(e.tags) != 10 or e.tags[:3] != ["shared_journey", "travel", "completed"]:
            continue
        if person_id in e.involved:
            days += int(e.impacts["days"])
            leave += int(e.impacts["player_leave_days"] if person_id == e.involved[0] else e.impacts["companion_leave_days"])
    return days, leave


def _adult(world, pid, year=None):
    c = world.characters.get(pid)
    return c is not None and c.id == pid and (world.current_year if year is None else year)-c.birth_year >= 18


def _free(world, person):
    year=world.current_year
    return person.death_year is None and not (
        any(c.caught and c.sentence_years > 0 and c.year <= year < c.year+c.sentence_years for c in person.criminal_history)
        or any(c.severity >= 0.5 for c in person.health.chronic_conditions))


def _participants(world, target_id, mode):
    p=world.protagonist_id
    if world.schema_version != 2 or getattr(world, "_historical_money_replay", False):
        raise ValueError("Shared journeys require current corrected simulation rules.")
    if mode not in ("solo","social","date") or type(target_id) is not str or not 1<=len(target_id)<=128:
        raise ValueError("Invalid participant or journey mode.")
    if not _adult(world,p) or not _adult(world,target_id):
        raise ValueError("Travel and proposals require living adults (18+).")
    person,npc=world.protagonist(),world.characters[target_id]
    if derive_life_context(world).status in ("deceased","hospitalized","incarcerated") or not _free(world,npc):
        raise ValueError("Travel or proposals are unavailable in the participants' present circumstances.")
    if mode=="solo":
        if p!=target_id:raise ValueError("Solo travel must name only your own character.")
    elif p==target_id or world.graph.get(p,target_id) is None or world.graph.get(target_id,p) is None:
        raise ValueError("Select a known reciprocal contact.")
    if mode=="date":
        validate_relationship(world)
        family = FamilyTree.from_graph(world.graph, character_ids=world.characters)
        if excludes_romance(world.graph, family, p, target_id):
            raise ValueError("Family members cannot date or propose marriage to each other.")
        j = world.relationship_journey
        if (j is None or j.status not in ("dating", "committed") or
                (j.protagonist_id, j.participant_id) != (p, target_id)):
            raise ValueError("Romantic travel or proposal requires an active consensual adult non-kin relationship.")
    return person,npc


def _rank(world, target_id, scope):
    person=world.characters[target_id]
    o,c,e,a,n=person.traits.to_ocean_unit()
    scores={"culture":0.7*o+0.3*c,"nature":0.45*o+0.55*(1-e),
            "relax":0.5*n+0.5*person.health.stress_load,"social":0.65*e+0.35*a}
    ranked=[]
    # A specific recorded location supersedes the legacy world default.
    home_text=" ".join((world.location if person.location_id=="hometown" else "",person.location_id,
        world.locations[person.location_id].name if person.location_id in world.locations else "")).lower()
    for destination,spec in DESTINATIONS.items():
        if spec[0]!=scope: continue
        if scope=="international" and any(marker in home_text for marker in FOREIGN_HOME_MARKERS[destination]):
            continue
        # Stable per-world/person tie break; NOT historical interest or an invented memory.
        tie=int(_digest([world.seed,target_id,destination])[:8],16)/0xffffffff
        ranked.append((scores[spec[-1]]+0.12*tie,destination))
    ranked.sort(reverse=True)
    return [key for _,key in ranked]


def preferences(world: WorldState,target_id: str,scope: Scope):
    if scope not in ("local","domestic","international") or not _adult(world,target_id):
        raise ValueError("Choose a valid adult and travel scope.")
    p,npc=_participants(world,target_id,"solo" if target_id==world.protagonist_id else "social")
    choices=_rank(world,target_id,scope)
    if not choices:raise ValueError("No destination can be established within the selected scope.")
    return {"target_id":target_id,"participant_name":npc.name,"scope":scope,
            "destination":choices[0],"destination_name":DESTINATIONS[choices[0]][1],
            "experiences":list(DESTINATIONS[choices[0]][6]),
            "alternatives":[{"id":k,"name":DESTINATIONS[k][1],"experiences":list(DESTINATIONS[k][6])} for k in choices[1:]],
            "basis":"Current personality, stress and deterministic individual preference; not a remembered lifelong dream.",
            "note":"Named locations are simulated; foreign scope is relative to fictional home. No real booking or recorded choice yet."}


def _quote(destination, days, num):
    _,_,transport,room,meals,activities,_,_=DESTINATIONS[destination]
    return {"transport_cents":transport*num, "accommodation_cents":room*(days-1),
            "meals_cents":meals*num*days, "activities_cents":activities*num*days}


def _leave(world, person, days):
    _,used=_used(world,person.id)
    career=person.career
    employed=career.current_occupation is not None
    # Calendar-day approximation, intentionally not an employer/employment contract.
    needed=(days*5+6)//7 if employed else 0
    cap=min(30,12+int(career.performance_score*20)) if employed else 0
    remaining=max(0,cap-used)
    approved=not employed or (needed<=remaining and (days<=7 or career.performance_score>=0.32))
    return {"employed":employed,"workdays_requested":needed,"capacity_workdays":cap,
            "used_workdays":used,"remaining_workdays":remaining,"approved":approved,
            "note":"Fictional annual leave allowance derived from current occupation and performance; no actual payroll or work-calendar model."}


def _school(person):
    record=person.education_record
    return bool(record.college_enrolled and (record.college_years or 0)<4
                or record.graduate_enrolled and (record.graduate_years or 0)<4)


def _travel_tags(phase,mode,destination,days,digest,response,reason,scope):
    return ["shared_journey","travel",phase,mode,destination,str(days),digest,response,reason,scope]


def _proposal_tags(phase,digest,response,reason,jid):
    return ["shared_journey","proposal",phase,"date",jid,"0",digest,response,reason,"none"]


def _historic_consent(world,p,n,index,year):
    from .relationship_journey import at_event
    j=at_event(world,p,n,index)
    return (j is not None and (j.protagonist_id,j.participant_id)==(p,n) and
            any(s.action=="invite_date" and s.response=="accept" and s.event_index<index and s.year<=year for s in j.steps)
            and not any(s.action in ("withdraw","npc_end","close_impossible") and s.event_index<index for s in j.steps))


def _mem_link(world,pid,event,index):
    return any(m.year==event.year and m.involved==event.involved and
               m.tags==["shared_journey", "completed", f"event_index:{index}"] and
               m.text==event.description and m.valence==event.impacts["enjoyment"]
               for m in world.characters[pid].memories)


def _request_counts(world,p,kind):
    return sum(e.year==world.current_year and e.actor_id==p and e.tags[:3]==["shared_journey",kind,"request"] for _,e in _rows(world))


def validate_committed_world(world: WorldState):
    if any(e.origin==ORIGIN for e in world.event_log[MAX_EVENTS:]):
        raise ValueError("Shared journey exceeds bounded evidence domain.")
    rows=_rows(world); by_index=dict(rows); seen=set(); counts=Counter(); duration=Counter(); leave=Counter(); engaged=set()
    for index,request in rows:
        if index in seen:continue
        t=request.tags
        if len(t)!=10 or t[:1]!=["shared_journey"] or t[2]!="request":
            raise ValueError("Orphan shared journey evidence.")
        _,kind,_,mode,dest,day_text,digest,response,reason,scope=t
        if (len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest)
            or not request.involved or len(set(request.involved))!=len(request.involved)
            or any(not _adult(world,pid,request.year) for pid in request.involved)
            or request.actor_id!=request.involved[0] or request.year>world.current_year):
            raise ValueError("Invalid journey request identity or evidence.")
        p=request.involved[0]; n=request.involved[-1]
        if len(request.involved)!=(1 if mode=="solo" else 2) or mode not in ("date","social","solo"):
            raise ValueError("Invalid historic journey participants.")
        for pid in request.involved:
            death=world.characters[pid].death_year
            if death is not None and (death<request.year or (death==request.year and not any(
                i>index+(2 if kind=="travel" and response=="accept" else 1) and e.year==death and "death" in e.tags and pid in e.involved
                for i,e in enumerate(world.event_log)))):
                raise ValueError("Historic journey after death.")
        if mode=="date" and (not _historic_consent(world,p,n,index,request.year) or
            excludes_romance(world.graph,FamilyTree.from_graph(world.graph,character_ids=world.characters),p,n)):
            raise ValueError("Romantic journey lacks recorded independent consent.")
        counts[(p,request.year,kind)]+=1
        if counts[(p,request.year,kind)]>(MAX_PROPOSALS if kind=="travel" else 1):
            raise ValueError("Shared journey request capacity exceeded.")
        reply=by_index.get(index+1)
        if request.category!=("family" if kind=="proposal" else "social") or request.title!=("Marriage proposal: request" if kind=="proposal" else "Shared journey: request"):
            raise ValueError("Journey request title or category mismatch.")
        if kind=="proposal":
            from .relationship_journey import at_event
            j=at_event(world,p,n,index)
            if (mode!="date" or scope!="none" or day_text!="0" or j is None or dest!=j.journey_id or
                response not in ("accept","decline") or reason not in PROPOSAL_REASONS or
                (response=="accept")!=(reason in PROPOSAL_ACCEPT) or request.impacts or
                type(request.cause_id) is not int or not 0<=request.cause_id<index):
                raise ValueError("Invalid proposal evidence.")
            cause=world.event_log[request.cause_id]
            if cause.involved!=[p,n] or cause.year>request.year or cause.origin not in (ORIGIN,"rule:relationship_journey","rule:living_moments"):
                raise ValueError("Proposal lacks preceding shared evidence.")
            if response=="accept":
                if not any(s.action=="commit_relationship" and s.response=="accept" and s.event_index<index for s in j.steps):
                    raise ValueError("Engagement lacks preceding independent commitment.")
                if (cause.origin!=ORIGIN or cause.tags[:4]!=["shared_journey","travel","completed","date"]
                    or cause.actor_id!=p or cause.impacts.get("enjoyment",0)<=0.25
                    or not 0<=request.year-cause.year<=3):
                    raise ValueError("Engagement lacks recent positive shared trip evidence.")
            if dest in engaged:raise ValueError("Duplicate engagement.")
            if response=="accept":engaged.add(dest)
            if (reply is None or reply.tags!=_proposal_tags("response",digest,response,reason,dest) or
                reply.actor_id!=n or reply.category!="family" or reply.title!="Marriage proposal: response" or reply.cause_id!=index or reply.year!=request.year or
                reply.involved!=request.involved or reply.impacts):
                raise ValueError("Missing independent proposal response.")
            seen.update((index,index+1)); continue
        if (kind!="travel" or dest not in DESTINATIONS or scope!=DESTINATIONS[dest][0] or
            day_text not in {str(x) for x in range(1,31)} or response not in ("accept","decline","alternative") or
            reason not in TRAVEL_REASONS or (response=="accept")!=(reason=="ready") or request.cause_id is not None):
            raise ValueError("Invalid travel request.")
        days=int(day_text); quote=_quote(dest,days,len(request.involved)); total=sum(quote.values())
        if request.impacts!={"days":float(days),"quoted_cents":float(total),**{k:float(v) for k,v in quote.items()}}:
            raise ValueError("Travel quote mismatch.")
        non_npc=mode=="solo" or reason in ("player_leave_denied","companion_leave_denied","school_obligations",
                                           "budget_exceeded","annual_duration_exhausted")
        actor=None if non_npc else n
        if (reply is None or reply.tags!=_travel_tags("response",mode,dest,days,digest,response,reason,scope) or
            reply.actor_id!=actor or reply.category!="social" or reply.title!="Shared journey: response" or reply.cause_id!=index or reply.year!=request.year or
            reply.involved!=request.involved or reply.impacts):
            raise ValueError("Missing travel response.")
        seen.update((index,index+1))
        if response!="accept":continue
        end=by_index.get(index+2)
        if (end is None or end.tags!=_travel_tags("completed",mode,dest,days,digest,response,reason,scope) or
            end.actor_id!=p or end.category!="social" or end.title!="Shared journey: completed" or end.cause_id!=index+1 or end.year!=request.year or end.involved!=request.involved or
            set(end.impacts)!={"days","spent_cents","player_leave_days","companion_leave_days",
                              "vitality_delta","stress_delta","trust_delta","affection_delta","enjoyment"}):
            raise ValueError("Missing exact travel completion.")
        v=end.impacts
        if (not all(math.isfinite(x) for x in v.values()) or v["days"]!=days or v["spent_cents"]!=total or
            any(v[k] not in (0.,float((days*5+6)//7)) for k in ("player_leave_days","companion_leave_days")) or
            (mode=="solo" and (v["companion_leave_days"] or v["trust_delta"] or v["affection_delta"])) or
            not -0.5<=v["vitality_delta"]<=3.01 or not -0.121<=v["stress_delta"]<=0.031 or
            not -2.01<=v["trust_delta"]<=8.01 or not -2.01<=v["affection_delta"]<=10.01 or not -1<=v["enjoyment"]<=1):
            raise ValueError("Invalid measured travel consequence.")
        for pid in request.involved:
            if not _mem_link(world,pid,end,index+2):raise ValueError("Missing participant travel memory.")
            duration[(pid,request.year)]+=days
            leave[(pid,request.year)]+=int(v["player_leave_days"] if pid==p else v["companion_leave_days"])
            if duration[(pid,request.year)]>MAX_DAYS or leave[(pid,request.year)]>30:
                raise ValueError("Travel or leave capacity exceeds bounded ledger.")
        seen.add(index+2)
    if seen!=set(by_index):raise ValueError("Unpaired shared journey evidence.")


def _travel_participants(world, target_id, mode):
    participants = _participants(world, target_id, mode)
    # A refusal of shared travel applies across social/date and quote variants.
    # Budget and leave outcomes lack a responding NPC. Alternatives stay open.
    if mode != "solo":
        for index, event in reversed(_rows(world)):
            if (event.year == world.current_year and event.actor_id == target_id
                    and event.involved == [world.protagonist_id, target_id]
                    and event.tags[:3] == ["shared_journey", "travel", "response"]
                    and event.tags[7:9] == ["decline", "low_trust"]):
                raise ValueError(f"Shared travel was declined at event #{index}. Do not ask again this year.")
    if len(world.event_log) + 3 > MAX_EVENTS:
        raise ValueError("Insufficient history space for a trip.")
    if _request_counts(world, world.protagonist_id, "travel") >= MAX_PROPOSALS:
        raise ValueError("Yearly travel proposal capacity reached.")
    return participants


def _solo_blocker(world):
    try:
        _travel_participants(world, world.protagonist_id, "solo")
    except ValueError as error:
        return str(error)
    return None


def status(world: WorldState):
    validate_committed_world(world)
    p=world.protagonist_id; days,leave=_used(world,p)
    recent=[{"event_index":i,"year":e.year,"participants":e.involved,
             "kind":e.tags[1],"phase":e.tags[2],"mode":e.tags[3],
             "destination":e.tags[4] if e.tags[1]=="travel" else None,
             "response":e.tags[7],"reason":e.tags[8],"description":e.description,"impacts":e.impacts}
            for i,e in _rows(world) if p in e.involved and e.tags[2] in ("response","completed")]
    j=world.relationship_journey
    engagement=next((x for x in reversed(recent) if j and world.event_log[x["event_index"]].tags[4]==j.journey_id and x["kind"]=="proposal" and x["response"]=="accept"),None)
    from .personal_contracts import married
    if j is None or j.status not in ("dating","committed") or married(world,j):engagement=None
    return {**({"spouse_id":j.participant_id} if married(world,j) else {}),
            "year":world.current_year,"protagonist_id":p,"solo_blocker":_solo_blocker(world),"days_used":days,"days_remaining":MAX_DAYS-days,
            "workdays_used":leave,"leave":_leave(world,world.protagonist(),1),
            "remaining_travel_proposals":max(0,MAX_PROPOSALS-_request_counts(world,p,"travel")),
            "remaining_marriage_proposals":0 if engagement or married(world,j) else max(0,1-_request_counts(world,p,"proposal")),
            "engagement":engagement,"recent":recent[-12:],
            "catalog":[{"id":k,"scope":s[0],"name":s[1],"experiences":list(s[6])} for k,s in DESTINATIONS.items()],
            "note":"Travel occupies bounded fictional days and leave, not annual clock progression. Engagement is not marriage."}


def preview(world: WorldState,target_id: str,days: int,scope: Scope,mode: Mode,budget_cents: int):
    validate_committed_world(world)
    if (type(days) is not int or not 1<=days<=30 or scope not in ("local","domestic","international") or
        type(budget_cents) is not int or not 0<=budget_cents<=MAX_BUDGET_CENTS):
        raise ValueError("Choose 1–30 days, a valid scope and bounded fictional budget.")
    person, npc = _travel_participants(world, target_id, mode)
    p = person.id
    pref=preferences(world,target_id,scope); destination=pref["destination"]
    participants=[p] if mode=="solo" else [p,target_id]
    costs=_quote(destination,days,len(participants)); total=sum(costs.values())
    if person.finances.money_cents is None:
        raise ValueError("Travel requires canonical fictional balances.")
    cash=person.finances.cents("liquid_savings")
    pl=_leave(world,person,days); nl=None if mode=="solo" else _leave(world,npc,days)
    rel=None if mode=="solo" else world.graph.get(target_id,p)
    from .personal_contracts import calendar
    elapsed=max(calendar(world,pid) for pid in participants)
    def response_for(duration):
        if sum(_quote(destination,duration,len(participants)).values())>min(cash,budget_cents):
            return "decline","budget_exceeded"
        if elapsed+duration>365 or any(_used(world,pid)[0]+duration>MAX_DAYS for pid in participants):
            return "alternative","annual_duration_exhausted"
        if not _leave(world,person,duration)["approved"]:
            return "alternative","player_leave_denied"
        if mode!="solo" and not _leave(world,npc,duration)["approved"]:
            return "alternative","companion_leave_denied"
        if duration>7 and any(_school(world.characters[pid]) for pid in participants):
            return "alternative","school_obligations"
        if rel is not None and (rel.trust<25 or rel.affection<-10 or rel.conflict>=55):
            return "decline","low_trust"
        if min(person.health.vitality,npc.health.vitality)<35:
            return "alternative","health_or_rest"
        if rel is not None and duration>7 and (rel.trust<35 or npc.health.stress_load>0.85):
            return "alternative","shorter_trip_preferred"
        return "accept","ready"
    response,reason=response_for(days)
    alternatives=[]
    if response=="alternative":
        # Exact same predicate as the requested duration, bounded by 30; every
        # shorter suggestion is independently feasible in the current world.
        supported=[d for d in range(days-1,0,-1) if response_for(d)==("accept","ready")]
        if supported:
            alternatives=[supported[0]]
            if 7 in supported and supported[0]!=7:alternatives.append(7)
    offer={"target_id":target_id,"participant_name":npc.name,"protagonist_id":p,"participants":participants,
           "year":world.current_year,"days":days,"scope":scope,"mode":mode,"destination":destination,
           "destination_name":pref["destination_name"],"experiences":pref["experiences"],"preference_basis":pref["basis"],
           "budget_cents":budget_cents,"quoted_cents":total,"cost_breakdown":costs,"payer":"player for all participants",
           "leave":{"player":pl,"companion":nl},"response":response,"reason":reason,"alternative_days":alternatives}
    offer["offer_digest"]=_digest([offer,world.seed,len(world.event_log),cash,
        [world.characters[x].model_dump() for x in participants],
        rel.model_dump() if rel else None,world.relationship_journey.digest() if world.relationship_journey else None])
    return {**offer,"note":"Read-only fictional quote, predicted response and employer decision; confirm to record them. Nothing booked, charged or committed on preview. A shorter trip needs a fresh preview."}


def _append(world,kind,phase,actor,cause,participants,tags,desc,impacts=None):
    i=len(world.event_log)
    world.event_log.append(Event(year=world.current_year,category="family" if kind=="proposal" else "social",
        title=("Marriage proposal: " if kind=="proposal" else "Shared journey: ")+phase,
        description=desc,involved=participants,actor_id=actor,cause_id=cause,origin=ORIGIN,tags=tags,
        impacts=impacts or {},ripple_horizon=0))
    return i


def decide(world: WorldState,target_id: str,days: int,scope: Scope,mode: Mode,budget_cents: int,offer_digest: str):
    q=preview(world,target_id,days,scope,mode,budget_cents)
    if type(offer_digest) is not str or offer_digest!=q["offer_digest"]:raise ValueError("Stale or altered shared journey offer; preview again.")
    p=world.protagonist_id;n=target_id;participants=q["participants"];dest=q["destination"];response=q["response"];reason=q["reason"]
    name=q["participant_name"];label=q["destination_name"]
    def event(phase,actor,cause,desc,impacts=None):
        return _append(world,"travel",phase,actor,cause,participants,
            _travel_tags(phase,mode,dest,days,offer_digest,response,reason,scope),desc,impacts)
    request=event("request",p,None,f"You requested a {days}-day fictional trip to {label}"+(f" with {name}." if mode!="solo" else "."),
                  {"days":float(days),"quoted_cents":float(q["quoted_cents"]),**{k:float(v) for k,v in q["cost_breakdown"].items()}})
    non_npc=mode=="solo" or reason in ("player_leave_denied","companion_leave_denied","school_obligations",
                                       "budget_exceeded","annual_duration_exhausted")
    reply=event("response",None if non_npc else n,request,
        ("The fictional travel and leave conditions permit this exact trip." if mode=="solo" else
         f"{name} independently accepted the exact trip and fictional leave conditions permit it.") if response=="accept"
        else f"Trip not accepted: {reason.replace('_',' ')}. No trip or spending; a revised offer requires confirmation.")
    if response!="accept":
        validate_committed_world(world);return world.event_log[reply]
    person,npc=world.protagonist(),world.characters[n]
    person.finances.post("liquid_savings",debit=q["quoted_cents"])
    _,_,extra,agree,_=npc.traits.to_ocean_unit()
    enjoyment=max(-1.,min(1.,0.35+0.35*extra+0.35*agree-0.5*npc.health.stress_load))
    scale=days/30.
    old_v,old_s=person.health.vitality,person.health.stress_load
    person.health.vitality=min(100.,old_v+scale*(1.0+1.5*enjoyment))
    person.health.stress_load=max(0.,min(1.,old_s-scale*(0.05+0.065*enjoyment)))
    desc=f"You completed the {days}-day fictional trip to {label}"+(f" with {name}." if mode!="solo" else ".")
    desc+=" Experiences included "+", ".join(q["experiences"])+"."
    dt=da=0.
    if mode!="solo":
        rel=world.graph.get(n,p);ot,oa=rel.trust,rel.affection
        rel=world.graph.update_from_event(n,p,world.current_year,ORIGIN,scale*(4.+5.*enjoyment),scale*(3.+4.*enjoyment),desc)
        dt,da=rel.trust-ot,rel.affection-oa
    idx=event("completed",p,reply,desc,{"days":float(days),"spent_cents":float(q["quoted_cents"]),
        "player_leave_days":float(q["leave"]["player"]["workdays_requested"]),
        "companion_leave_days":float(0 if mode=="solo" else q["leave"]["companion"]["workdays_requested"]),
        "vitality_delta":person.health.vitality-old_v,"stress_delta":person.health.stress_load-old_s,
        "trust_delta":dt,"affection_delta":da,"enjoyment":enjoyment})
    for pid in participants:
        world.characters[pid].memories.append(Memory(year=world.current_year,text=desc,valence=enjoyment,salience=2.,
                     tags=["shared_journey","completed",f"event_index:{idx}"],involved=participants))
    validate_committed_world(world)
    return world.event_log[idx]


def _proposal_participants(world, target_id):
    validate_committed_world(world); person,npc=_participants(world,target_id,"date")
    p=person.id;j=world.relationship_journey
    if len(world.event_log) + 2 > MAX_EVENTS:
        raise ValueError("Insufficient history space for a proposal.")
    if _request_counts(world,p,"proposal")>=1:
        raise ValueError("One marriage proposal per fictional year.")
    if any(e.tags[:3]==["shared_journey","proposal","response"] and e.tags[4]==j.journey_id and e.tags[7]=="accept" for _,e in _rows(world)):
        raise ValueError("Already engaged; a proposal is not a wedding.")
    return person, npc


def eligibility(world: WorldState, target: str) -> dict[str, str | None]:
    """Advisory controls only. Each preview and commit rechecks eligibility."""
    blockers: dict[str, str | None] = {}
    for mode in ("social", "date", "proposal"):
        key = mode + "_blocker"
        try:
            if mode == "proposal":
                _proposal_participants(world, target)
            else:
                _travel_participants(world, target, mode)
        except ValueError as error:
            blockers[key] = str(error)
            if mode == "social":
                reason = str(error)
                if not _adult(world, world.protagonist_id) or not _adult(world, target):
                    reason = "A trip together requires two living adults (18+)."
                blockers[key] = reason + " This restriction concerns travel. Check local outings separately."
        else:
            blockers[key] = None
    return blockers


def preview_proposal(world: WorldState,target_id: str):
    person, npc = _proposal_participants(world, target_id)
    p = person.id
    j = world.relationship_journey
    positive=[(i,e) for i,e in _rows(world) if e.tags[:3]==["shared_journey","travel","completed"] and
              e.tags[3]=="date" and e.involved==[p,target_id] and e.impacts["enjoyment"]>0.25 and
              0<=world.current_year-e.year<=3 and _mem_link(world,target_id,e,i)]
    i=positive[-1][0] if positive else j.steps[-1].event_index
    rel=world.graph.get(target_id,p)
    o,c,e,a,n=npc.traits.to_ocean_unit()
    readiness=rel.trust*0.55+max(0.,rel.affection)*0.35+max(0.,min(1.,npc.values_alignment.get("family",0.5)))*10.
    response,reason="accept","recorded_readiness"
    if j.status!="committed":response,reason="decline","relationship_not_committed"
    elif not positive:response,reason="decline","insufficient_shared_history"
    elif rel.trust<60 or rel.affection<45 or rel.conflict>=35 or readiness<60.:response,reason="decline","not_ready"
    elif npc.health.stress_load>0.85 or (npc.values_alignment.get("freedom",0.5)>0.8 and a<0.35):
        response,reason="decline","different_priorities"
    offer={"target_id":target_id,"participant_name":npc.name,"protagonist_id":p,"year":world.current_year,
           "relationship_status":j.status,"response":response,"reason":reason,"evidence_index":i,
           "quoted_cents":0,"is_marriage":False,
           "readiness_basis":{"trust":rel.trust,"affection":rel.affection,"conflict":rel.conflict,
                              "recent_positive_trips":len(positive),"readiness_score":readiness}}
    offer["offer_digest"]=_digest([offer,world.seed,len(world.event_log),j.digest(),npc.model_dump(),rel.model_dump()])
    return {**offer,"note":"Separate proposal; an independent acceptance records engagement only, never a wedding or spouse. A refusal changes neither the relationship stage nor finances."}


def decide_proposal(world: WorldState,target_id: str,offer_digest: str):
    q=preview_proposal(world,target_id)
    if type(offer_digest) is not str or offer_digest!=q["offer_digest"]:raise ValueError("Stale or altered proposal; preview again.")
    p=world.protagonist_id;n=target_id;name=q["participant_name"];jid=world.relationship_journey.journey_id
    response,reason=q["response"],q["reason"]
    k=_append(world,"proposal","request",p,q["evidence_index"],[p,n],_proposal_tags("request",offer_digest,response,reason,jid),
              f"You asked {name} to marry you. No wedding was held.")
    i=_append(world,"proposal","response",n,k,[p,n],_proposal_tags("response",offer_digest,response,reason,jid),
              f"{name} accepted your marriage proposal; you are engaged, not married." if response=="accept"
              else f"{name} declined the marriage proposal: {reason.replace('_',' ')}. Your existing relationship status is unchanged.")
    validate_committed_world(world)
    return world.event_log[i]


def verify_transition(before,after,action,args):
    validate_committed_world(before);validate_committed_world(after)
    if after.event_log[:len(before.event_log)]!=before.event_log:raise ValueError("Earlier shared journey evidence changed.")
    if action in ("shared_journey_decide","marriage_proposal_decide"):
        expected=before.model_copy(deep=True)
        if action=="shared_journey_decide":
            decide(expected,**{k:args[k] for k in ("target_id","days","scope","mode","budget_cents","offer_digest")})
        else:decide_proposal(expected,args["target_id"],args["offer_digest"])
        if expected.model_dump()!=after.model_dump():
            raise ValueError("Shared journey candidate differs from exact deterministic replay.")
    elif any(e.origin==ORIGIN for e in after.event_log[len(before.event_log):]):
        raise ValueError("Shared journey evidence requires explicit confirmed action.")
