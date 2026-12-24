"""Bounded same-year, consented fictional outings; no calendar clock or free prose writes."""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from typing import Literal

from aetherweave.models.state import Event, Memory, WorldState
from aetherweave.models.family import FamilyTree, excludes_romance
from aetherweave.simulation.life_context import derive_life_context

Activity = Literal["gym", "healthy_dinner", "movie", "walk", "coffee", "museum", "cook_together", "study", "park"]
Mode = Literal["social", "date"]
# label, fictional total cost in cents (player pays for both), minutes, fitness, stress relief
CATALOG = {
    "gym": ("gym workout", 2000, 60, 0.4, 0.004),
    "healthy_dinner": ("healthy dinner", 4500, 75, 0.1, 0.003),
    "movie": ("movie", 2400, 120, 0., 0.005),
    "walk": ("walk", 0, 45, 0.2, 0.005),
    "coffee": ("coffee and conversation", 1200, 45, 0., 0.003),
    "museum": ("museum visit", 3000, 90, 0., 0.004),
    "cook_together": ("cook together", 1600, 75, 0.1, 0.004),
    "study": ("study together", 0, 60, 0., 0.001),
    "park": ("time at the park", 0, 60, 0.1, 0.004),
}
ORIGIN = "rule:living_moments"
MAX_EVENTS = 20_000
MAX_PER_YEAR = 8
MAX_PER_CONTACT = 2


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def _agenda(activities):
    if (type(activities) is not list or not 1 <= len(activities) <= 3
            or any(type(a) is not str or a not in CATALOG for a in activities)
            or len(set(activities)) != len(activities)):
        raise ValueError("Choose one to three distinct activities from the catalog.")
    return [CATALOG[a] for a in activities]


def _unavailable(person, year):
    return (person.death_year is not None or person.birth_year > year or
            any(c.caught and c.sentence_years > 0 and c.year <= year < c.year+c.sentence_years
                for c in person.criminal_history) or
            any(c.severity >= 0.5 for c in person.health.chronic_conditions))


def _record_tags(phase, mode, activities, digest, response, reason):
    return ["living_moment", phase, mode, ",".join(activities), digest, response, reason]


def _records(world):
    return [(i,e) for i,e in enumerate(world.event_log[:MAX_EVENTS]) if e.origin == ORIGIN]


def validate_committed_world(world: WorldState):
    if any(e.origin==ORIGIN for e in world.event_log[MAX_EVENTS:]):
        raise ValueError("Moment exceeds evidence limit")
    rows = _records(world)
    # No new moment records can be created beyond the bounded evidence domain.
    if not rows:
        return
    all_rows = {i:e for i,e in rows}
    counts, pairs = Counter(), Counter()
    seen = set()
    for index, event in rows:
        if index in seen:
            continue
        if len(event.tags) != 7 or event.tags[:2] != ["living_moment","request"]:
            raise ValueError("Orphan moment event")
        _,_,mode,sequence,digest,response,reason = event.tags
        activities = sequence.split(",")
        specs = _agenda(activities)
        if (mode not in ("social","date") or response not in ("accept","decline","alternative") or
                reason not in ("ready","low_trust","different_preference","needs_rest") or
                len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest) or
                len(event.involved)!=2 or len(set(event.involved))!=2 or
                not all(pid in world.characters for pid in event.involved) or
                event.actor_id!=event.involved[0] or event.year>world.current_year or event.cause_id is not None):
            raise ValueError("Invalid moment request")
        p,n=event.involved
        for pid in (p,n):
            person=world.characters[pid]
            if event.year-person.birth_year < (18 if mode=="date" else 5) or (
                person.death_year is not None and person.death_year<event.year):
                raise ValueError("Ineligible historic moment participant")
        if mode=="date":
            from .relationship_journey import at_event
            journey=at_event(world,p,n,index)
            if (excludes_romance(world.graph,FamilyTree.from_graph(world.graph,character_ids=world.characters),p,n)
                or journey is None or (journey.protagonist_id,journey.participant_id)!=(p,n)
                or not any(step.action=="invite_date" and step.response=="accept" and step.event_index<index and step.year<=event.year for step in journey.steps)
                or any(step.action in ("withdraw","npc_end","close_impossible") and step.event_index<index for step in journey.steps)):
                raise ValueError("Romantic moment lacks active historic consent")
        if event.impacts!={"quoted_cents":float(sum(s[1] for s in specs)),"minutes":float(sum(s[2] for s in specs))}:
            raise ValueError("Moment quote mismatch")
        counts[(event.year,p)]+=1;pairs[(event.year,p,n)]+=1
        if counts[(event.year,p)]>MAX_PER_YEAR or pairs[(event.year,p,n)]>MAX_PER_CONTACT:
            raise ValueError("Moment capacity exceeded")
        reply=all_rows.get(index+1)
        if (reply is None or reply.tags!=_record_tags("response",mode,activities,digest,response,reason) or
                reply.year!=event.year or reply.involved!=event.involved or reply.actor_id!=n or
                reply.cause_id!=index or reply.impacts):
            raise ValueError("Missing exact moment response")
        seen.update((index,index+1))
        if response=="accept":
            done=all_rows.get(index+2)
            if (done is None or done.tags!=_record_tags("completed",mode,activities,digest,response,reason) or
                    done.year!=event.year or done.involved!=event.involved or done.actor_id!=p or
                    done.cause_id!=index+1 or set(done.impacts)!={"spent_cents","minutes","vitality_delta","stress_delta","trust_delta","affection_delta","enjoyment"}):
                raise ValueError("Missing moment completion evidence")
            v=done.impacts
            if (v["spent_cents"]!=event.impacts["quoted_cents"] or v["minutes"]!=event.impacts["minutes"] or
                    not all(math.isfinite(x) for x in v.values()) or not -1<=v["enjoyment"]<=1 or
                    not 0<=v["vitality_delta"]<=0.71 or not -0.016<=v["stress_delta"]<=0.006 or
                    not -1.01<=v["trust_delta"]<=2.01 or not -1.01<=v["affection_delta"]<=3.01):
                raise ValueError("Moment completion outside measured bounds")
            seen.add(index+2)
    if seen!=set(all_rows):
        raise ValueError("Unpaired moment evidence")


def status(world: WorldState):
    validate_committed_world(world)
    p=world.protagonist_id
    recent=[{"event_index":i,"year":e.year,"participants":e.involved,"activities":e.tags[3].split(","),
              "mode":e.tags[2],"response":e.tags[5],"description":e.description,"impacts":e.impacts}
             for i,e in _records(world) if p in e.involved and e.tags[1] in ("completed","response")]
    used=sum(1 for _,e in _records(world) if e.year==world.current_year and e.actor_id==p and e.tags[1]=="request")
    return {"year":world.current_year,"remaining_proposals":max(0,MAX_PER_YEAR-used),"catalog":[
        {"id":a,"label":s[0],"cost_cents":s[1],"minutes":s[2]} for a,s in CATALOG.items()],
        "recent":recent[-8:],"note":"One bounded outing, not a new calendar clock. Read-only; preview exact sequence before confirming."}


def _participants(world: WorldState, target_id: str, mode: Mode):
    p=world.protagonist_id
    if (world.schema_version!=2 or type(target_id) is not str or not 1<=len(target_id)<=128 or
        p==target_id or target_id not in world.characters or mode not in ("social","date") or
        len(world.event_log)+3>MAX_EVENTS):
        raise ValueError("Invalid or unavailable outing proposal.")
    player,npc=world.protagonist(),world.characters[target_id]
    a,b=world.graph.get(p,target_id),world.graph.get(target_id,p)
    if a is None or b is None or min(world.current_year-player.birth_year,world.current_year-npc.birth_year)<5:
        raise ValueError("Choose a known reciprocal living contact age five or older.")
    if derive_life_context(world).status in ("deceased","hospitalized","incarcerated") or _unavailable(npc,world.current_year):
        raise ValueError("An outing is not available in the participants' present circumstances.")
    age=world.current_year-player.birth_year
    if mode=="date":
        j=world.relationship_journey
        if (age<18 or world.current_year-npc.birth_year<18 or
            excludes_romance(world.graph,FamilyTree.from_graph(world.graph,character_ids=world.characters),p,target_id) or
            j is None or j.status not in ("dating","committed") or (j.protagonist_id,j.participant_id)!=(p,target_id)):
            raise ValueError("A date requires an active recorded journey between distinct living non-kin adults.")
    requests=[e for _,e in _records(world) if e.year==world.current_year and e.actor_id==p and e.tags[1]=="request"]
    if len(requests)>=MAX_PER_YEAR or sum(e.involved==[p,target_id] for e in requests)>=MAX_PER_CONTACT:
        raise ValueError("Yearly outing limit reached. Make other choices or advance explicitly.")
    return player, npc, a, b, age, len(requests)


def outing_options(world: WorldState, target: str) -> dict:
    """Offer modes and age-appropriate activities. Preview still checks aggregate cost."""
    modes = []
    activities = []
    for mode in ("social", "date"):
        try:
            player, _, _, _, age, _ = _participants(world, target, mode)
        except ValueError:
            continue
        modes.append(mode)
        paid = age >= 18 and player.finances.money_cents is not None
        activities = [key for key, spec in CATALOG.items() if paid or spec[1] == 0]
    return {"modes": modes, "activities": activities}


def preview(world: WorldState,target_id: str,activities: list[Activity],mode: Mode,budget_cents: int):
    specs=_agenda(activities);validate_committed_world(world)
    if type(budget_cents) is not int or not 0 <= budget_cents <= 100_000:
        raise ValueError("Invalid or unavailable outing proposal.")
    player, npc, a, b, age, count = _participants(world, target_id, mode)
    p = world.protagonist_id
    cost=sum(s[1] for s in specs);minutes=sum(s[2] for s in specs)
    if cost and (age<18 or player.finances.money_cents is None):
        raise ValueError("Paid outings require an adult player with canonical fictional balances.")
    cash=player.finances.cents("liquid_savings")
    if cost>budget_cents or cost>cash:
        raise ValueError("The agenda exceeds the player-approved fictional budget or available savings.")
    openness,_,extraversion,_,_=npc.traits.to_ocean_unit()
    pref=(openness+extraversion)/2
    if b.trust<25 or b.affection<-10 or b.conflict>=55:
        response,reason="decline","low_trust"
    elif "gym" in activities and (npc.health.vitality<40 or player.health.vitality<40):
        response,reason="alternative","needs_rest"
    elif ("museum" in activities and openness<0.25 or "movie" in activities and pref<0.2):
        response,reason="alternative","different_preference"
    else:
        response,reason="accept","ready"
    offer={"target_id":target_id,"participant_name":npc.name,"protagonist_id":p,"year":world.current_year,
           "activities":activities,"labels":[s[0] for s in specs],"mode":mode,
           "budget_cents":budget_cents,"quoted_cents":cost,"minutes":minutes,
           "payer":"player for both","response":response,"reason":reason,
           "alternative_activities":["walk"] if response=="alternative" else [],
           "remaining_proposals":MAX_PER_YEAR-count}
    offer["offer_digest"]=_digest([offer,world.seed,len(world.event_log),cash,
        b.trust,b.affection,b.conflict,a.trust,npc.traits.model_dump(),
        player.health.model_dump(),npc.health.model_dump(),world.relationship_journey.digest() if world.relationship_journey else None])
    return {**offer,"note":"This is a read-only fictional proposal, not consent or completion. Confirm the exact displayed agenda and cost; a decline or alternative costs nothing. A suggested alternative requires a fresh preview."}


def decide(world: WorldState,target_id:str,activities:list[Activity],mode:Mode,budget_cents:int,offer_digest:str):
    offer=preview(world,target_id,activities,mode,budget_cents)
    if type(offer_digest) is not str or offer_digest!=offer["offer_digest"]:
        raise ValueError("Stale or altered moment offer; preview again.")
    p=world.protagonist_id;n=target_id;year=world.current_year
    response=offer["response"];reason=offer["reason"];name=world.characters[n].name
    agenda=", then ".join(offer["labels"])
    def append(phase,actor,cause,desc,impacts=None):
        i=len(world.event_log)
        world.event_log.append(Event(year=year,category="social",title="Living moment: "+phase,
            description=desc,involved=[p,n],actor_id=actor,cause_id=cause,origin=ORIGIN,
            tags=_record_tags(phase,mode,activities,offer_digest,response,reason),impacts=impacts or {},ripple_horizon=0))
        return i
    request=append("request",p,None,f"You invited {name} to {agenda}.",
                   {"quoted_cents":float(offer["quoted_cents"]),"minutes":float(offer["minutes"])})
    answer=append("response",n,request,f"{name} "+("accepted the exact outing." if response=="accept" else
        "declined the outing." if response=="decline" else "suggested a different outing; a new proposal is needed."))
    if response!="accept":
        validate_committed_world(world)
        return world.event_log[answer]
    person=world.protagonist();npc=world.characters[n];rel=world.graph.get(n,p)
    specs=_agenda(activities);cost=offer["quoted_cents"]
    if cost:person.finances.post("liquid_savings",debit=cost)
    # Small measurable effects, with variable enjoyment from the NPC's own traits and stress.
    _,_,extraversion,agreeableness,_=npc.traits.to_ocean_unit()
    enjoyment=max(-1.,min(1.,(extraversion+agreeableness)/2 - npc.health.stress_load*0.6 + 0.15))
    old_v,old_s=person.health.vitality,person.health.stress_load
    old_t,old_a=rel.trust,rel.affection
    person.health.vitality=min(100.,old_v+sum(s[3] for s in specs))
    person.health.stress_load=max(0.,min(1.,old_s-sum(s[4] for s in specs)*(0.5+enjoyment*0.5)))
    summary=f"You and {name} completed the {agenda} outing. {name} "+("enjoyed the time together." if enjoyment>=0.25 else "found the time together mixed.")
    rel=world.graph.update_from_event(n,p,year,ORIGIN,1.5+enjoyment,1.+enjoyment,summary)
    idx=append("completed",p,answer,summary,{"spent_cents":float(cost),"minutes":float(offer["minutes"]),
          "vitality_delta":person.health.vitality-old_v,"stress_delta":person.health.stress_load-old_s,
          "trust_delta":rel.trust-old_t,"affection_delta":rel.affection-old_a,"enjoyment":enjoyment})
    for who in (person,npc):
        who.memories.append(Memory(year=year,text=summary,valence=enjoyment,salience=2.,
             tags=["living_moment","completed",f"event_index:{idx}"],involved=[p,n]))
    validate_committed_world(world)
    return world.event_log[idx]


def verify_transition(before,after,action,args):
    validate_committed_world(before);validate_committed_world(after)
    if action=="living_moment_decide":
        expected=before.model_copy(deep=True)
        decide(expected,args["target_id"],args["activities"],args["mode"],args["budget_cents"],args["offer_digest"])
        if expected.model_dump()!=after.model_dump():
            raise ValueError("Moment candidate differs from exact deterministic replay.")
    elif any(e.origin==ORIGIN for e in after.event_log[len(before.event_log):]):
        raise ValueError("Moment evidence requires explicitly confirmed outing.")
